import com.sun.source.tree.*;
import com.sun.source.util.*;
import java.io.*;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.lang.model.element.*;
import javax.lang.model.type.*;
import javax.lang.model.util.*;
import javax.tools.*;

/** In-memory javac attribution. Never generate class files or run processors. */
class AnalyzeJava extends TreePathScanner<Void, Void> {
    private final Trees trees;
    private final Types types;
    private final Elements elements;
    private final Map<URI, String> names;
    // Attribution finishes before scanning. Cache positive and missing declarations
    // only for this JavacTask, keyed by compiler identity to preserve overloads.
    private final Map<ExecutableElement, String> methods = new IdentityHashMap<>();
    private ExecutableElement current;
    private int gaps;
    private final Map<String,String> libraries = new HashMap<>();
    private final Map<URI,NavigableSet<Long>> errors = new HashMap<>();

    AnalyzeJava(JavacTask task, Map<URI, String> names) {
        this.trees = Trees.instance(task);
        this.types = task.getTypes();
        this.elements = task.getElements();
        this.names = names;
    }

    static class Source extends SimpleJavaFileObject {
        final String body;
        Source(String path, String body) throws Exception {
            super(new URI("memory", null, "/" + path, null), Kind.SOURCE);
            this.body = body;
        }
        public CharSequence getCharContent(boolean ignoreErrors) { return body; }
    }

    static String encode(String s) {
        return Base64.getEncoder().encodeToString(s.getBytes(StandardCharsets.UTF_8));
    }

    static String decode(String s) {
        return new String(Base64.getDecoder().decode(s), StandardCharsets.UTF_8);
    }

    String method(ExecutableElement fn) {
        if (fn == null || fn.getKind() != ElementKind.METHOD) return null;
        if (!methods.containsKey(fn)) methods.put(fn, resolveMethod(fn));
        return methods.get(fn);
    }

    private String resolveMethod(ExecutableElement fn) {
        TreePath path = trees.getPath(fn);
        // An interface method has no body, but callers and implementations still meet there.
        if (path == null || !(path.getLeaf() instanceof MethodTree)) return null;
        String file = names.get(path.getCompilationUnit().getSourceFile().toUri());
        if (file == null) return null;
        Element owner = fn.getEnclosingElement();
        ArrayDeque<String> parts = new ArrayDeque<>();
        for (Element t = owner; t instanceof TypeElement; t = t.getEnclosingElement())
            parts.addFirst(t.getSimpleName().toString());
        String key = "java:" + file + "." + String.join(".", parts) + "." + fn.getSimpleName();
        long overloads = owner.getEnclosedElements().stream().filter(
            e -> e.getKind() == ElementKind.METHOD && e.getSimpleName().equals(fn.getSimpleName())
        ).count();
        if (overloads > 1) {
            var types = new StringJoiner(",", "(", ")");
            for (var arg : fn.getParameters()) types.add(arg.asType().toString());
            key += types.toString();
        }
        return key;
    }

    String value(VariableElement symbol) {
        if (!(symbol.getEnclosingElement() instanceof ExecutableElement owner)) return null;
        String name = method(owner);
        if (name == null) return null;
        return "value:" + name + ":" + symbol.getSimpleName();
    }

    void emit(Tree site, String from, String relation, String to) {
        CompilationUnitTree source = getCurrentPath().getCompilationUnit();
        emitAt(source, trees.getSourcePositions().getStartPosition(source, site), from, relation, to);
    }

    void emitAt(CompilationUnitTree source, long start, String from, String relation, String to) {
        if (from == null || to == null || from.equals(to) || start < 0) return;
        String path = names.get(source.getSourceFile().toUri());
        long line = source.getLineMap().getLineNumber(start);
        System.out.println(encode(path)+"\t"+encode(from)+"\t"+relation+"\t"+encode(to)+"\t"+line);
    }

    // Only literal concatenation and local, compiler-attributed String constants.
    // The Python reader checks the annotation import before using a hint.
    private String pathValue(TreePath path, int depth) {
        if (depth > 16) return null;
        Tree tree = path.getLeaf();
        if (tree instanceof LiteralTree literal && literal.getValue() instanceof String s) return s;
        if (tree instanceof BinaryTree sum && tree.getKind() == Tree.Kind.PLUS) {
            String left = pathValue(new TreePath(path, sum.getLeftOperand()), depth+1);
            String right = pathValue(new TreePath(path, sum.getRightOperand()), depth+1);
            return left == null || right == null ? null : left + right;
        }
        if ((tree instanceof MemberSelectTree || tree instanceof IdentifierTree)
                && trees.getElement(path) instanceof VariableElement field
                && trees.getPath(field) != null && field.getConstantValue() instanceof String s) return s;
        return null;
    }

    public Void visitAnnotation(AnnotationTree node, Void ignored) {
        String type = node.getAnnotationType().toString();
        if ((type.equals("Path") || type.equals("jakarta.ws.rs.Path") || type.equals("javax.ws.rs.Path"))
                && node.getArguments().size() == 1) {
            TreePath path = new TreePath(getCurrentPath(), node.getArguments().get(0));
            if (path.getLeaf() instanceof AssignmentTree pair)
                path = new TreePath(path, pair.getExpression());
            String value = pathValue(path, 0);
            if (value != null && value.length() <= 512) {
                CompilationUnitTree unit = getCurrentPath().getCompilationUnit();
                long offset = trees.getSourcePositions().getStartPosition(unit, node);
                emit(node, Long.toString(offset), "java_path_hint", "/" + value);
            }
        }
        return super.visitAnnotation(node, ignored);
    }

    void flow(ExpressionTree expression, String target) {
        if (expression == null || target == null) return;
        new TreePathScanner<Void, Void>() {
            public Void visitIdentifier(IdentifierTree node, Void ignored) {
                if (trees.getElement(getCurrentPath()) instanceof VariableElement input)
                    emit(node, value(input), "java_flows", target);
                return null;
            }
            public Void visitMethodInvocation(MethodInvocationTree node, Void ignored) {
                if (trees.getElement(getCurrentPath()) instanceof ExecutableElement fn) {
                    String resolved = method(fn);
                    if (resolved != null) emit(node, "return:" + resolved, "java_returns", target);
                }
                return null;
            }
            public Void visitLambdaExpression(LambdaExpressionTree node, Void ignored) { return null; }
        }.scan(new TreePath(getCurrentPath(), expression), null);
    }

    public Void visitClass(ClassTree node, Void ignored) {
        // Fields of a local/anonymous class do not belong to its enclosing method.
        ExecutableElement previous = current;
        current = null;
        super.visitClass(node, ignored);
        current = previous;
        return null;
    }

    String caller() {
        if (current != null) return method(current);
        // Name the owning declaration, not a synthetic constructor or a
        // method that happens to share the field name. Skip deferred lambdas.
        TreePath child = getCurrentPath();
        for (TreePath parent = child.getParentPath(); parent != null;
                child = parent, parent = parent.getParentPath()) {
            if (parent.getLeaf() instanceof LambdaExpressionTree) return null;
            if (!(parent.getLeaf() instanceof ClassTree)) continue;
            String member;
            if (child.getLeaf() instanceof BlockTree block) {
                member = block.isStatic() ? "<clinit>" : "<instance-init>";
            } else if (child.getLeaf() instanceof VariableTree field && field.getInitializer() != null) {
                member = "<field:" + field.getName() + ">";
            } else return null;
            ArrayDeque<String> parts = new ArrayDeque<>();
            for (Element type = trees.getElement(parent); type instanceof TypeElement t;
                    type = t.getEnclosingElement()) {
                if (t.getNestingKind() == NestingKind.LOCAL || t.getNestingKind() == NestingKind.ANONYMOUS) {
                    // Binary names distinguish anonymous allocations and same-named local classes.
                    String binary = elements.getBinaryName(t).toString();
                    if (binary.isEmpty()) return null;
                    parts.addFirst("<local:" + binary.substring(binary.lastIndexOf('.') + 1) + ">");
                    break;
                }
                parts.addFirst(t.getSimpleName().toString());
            }
            String file = names.get(parent.getCompilationUnit().getSourceFile().toUri());
            if (file == null || parts.isEmpty()) return null;
            return "java:" + file + "." + String.join(".", parts) + "." + member;
        }
        return null;
    }

    public Void visitMethod(MethodTree node, Void ignored) {
        ExecutableElement previous = current;
        current = trees.getElement(getCurrentPath()) instanceof ExecutableElement e ? e : null;
        overrides(node);
        super.visitMethod(node, ignored);
        current = previous;
        return null;
    }

    // Link an implementation to the closest declarations it overrides. This is a
    // candidate for dynamic dispatch, not proof of which bean runs.
    void overrides(MethodTree node) {
        if (current == null || method(current) == null
                || current.getModifiers().contains(Modifier.STATIC)
                || !(current.getEnclosingElement() instanceof TypeElement owner)) return;
        ArrayDeque<TypeMirror> pending = new ArrayDeque<>(types.directSupertypes(owner.asType()));
        Set<Element> seen = new HashSet<>();
        while (!pending.isEmpty()) {
            TypeMirror next = pending.poll();
            if (!(types.asElement(next) instanceof TypeElement parent) || !seen.add(parent)) continue;
            boolean found = false;
            for (Element member : parent.getEnclosedElements()) {
                if (member instanceof ExecutableElement base && elements.overrides(current, base, owner)) {
                    emit(node, method(current), "java_overrides", method(base));
                    found = true;
                }
            }
            if (!found) pending.addAll(types.directSupertypes(next));
        }
    }

    void gap(MethodInvocationTree node, Element target) {
        CompilationUnitTree unit = getCurrentPath().getCompilationUnit();
        var positions = trees.getSourcePositions();
        long start = positions.getStartPosition(unit, node);
        // javac inserts implicit super() calls with a start but no source end.
        if (start < 0 || positions.getEndPosition(unit, node) <= start) return;
        var select = node.getMethodSelect();
        String name = select instanceof IdentifierTree id ? id.getName().toString() :
            select instanceof MemberSelectTree member ? member.getIdentifier().toString() : "";
        if (name.equals("super") || name.equals("this")) return;
        gaps++;
        if (gaps > 25) return;
        String reason = target instanceof ExecutableElement fn && trees.getPath(fn) != null
            ? "no_body" : "no_declaration";
        long line = unit.getLineMap().getLineNumber(start);
        long column = start - unit.getLineMap().getStartPosition(line) + 1;
        System.out.println("site\t"+line+"\t"+column+"\t"+reason+"\t"+encode(name.length() <= 80 ? name : ""));
    }

    // Attribute the wrapper and URI getter separately. Neither the wrapper name
    // nor a method named "get...Uri" alone establishes an HTTP call.
    String requestVerb(ExecutableElement fn) {
        MethodTree body = trees.getTree(fn);
        if (fn.getParameters().isEmpty() || body == null || body.getBody() == null) return null;
        String first = fn.getParameters().get(0).getSimpleName().toString();
        String verb = null, request = null;
        for (StatementTree stmt : body.getBody().getStatements()) {
            if (!(stmt instanceof VariableTree local)) continue;
            ExpressionTree value = local.getInitializer();
            while (value instanceof MethodInvocationTree call
                    && call.getMethodSelect() instanceof MemberSelectTree selected) {
                String name = selected.getIdentifier().toString();
                if (selected.getExpression().toString().equals("RequestEntity")
                        && Set.of("post","put","get","patch","delete").contains(name)
                        && call.getArguments().size() == 1 && call.getArguments().get(0).toString().equals(first)) {
                    verb = name.toUpperCase(Locale.ROOT);
                    request = local.getName().toString();
                }
                if (name.equals("exchange") && !call.getArguments().isEmpty()
                        && call.getArguments().get(0).toString().equals(request)) return verb;
                value = selected.getExpression();
            }
        }
        return null;
    }

    void wrappedHttp(MethodInvocationTree node, ExecutableElement target) {
        if (node.getArguments().isEmpty() || !(node.getArguments().get(0) instanceof MethodInvocationTree getter)
                || !getter.getArguments().isEmpty()) return;
        Element symbol = trees.getElement(new TreePath(getCurrentPath(), getter));
        if (!(symbol instanceof ExecutableElement accessor) || method(accessor) == null) return;
        MethodTree decl = trees.getTree(accessor);
        if (decl.getBody() == null) return;
        var statements = decl.getBody().getStatements();
        if (statements.size()!=1 || !(statements.get(0) instanceof ReturnTree result)
                || !(result.getExpression() instanceof MethodInvocationTree uri)
                || !(uri.getMethodSelect() instanceof MemberSelectTree select)
                || !select.getIdentifier().contentEquals("toUri")
                || !(select.getExpression() instanceof NewClassTree service)
                || !service.getIdentifier().toString().equals("ServiceUri")
                || service.getArguments().size()!=3
                || !(service.getArguments().get(0) instanceof NewClassTree host)
                || !host.getIdentifier().toString().equals("Hostname") || host.getArguments().size()!=1
                || !(host.getArguments().get(0) instanceof LiteralTree label)
                || !(label.getValue() instanceof String name) || !name.matches("[a-z][a-z0-9-]*")
                || !(service.getArguments().get(2) instanceof LiteralTree endpoint)
                || !(endpoint.getValue() instanceof String path) || !path.matches("/[a-zA-Z0-9_./-]*")) return;
        String verb = requestVerb(target);
        if (verb != null) emit(node, caller(), "java_http", "service-http:"+verb+" "+name+path);
    }

    // The erased binary signature distinguishes overloads and nested types.
    String descriptor(TypeMirror type) {
        TypeMirror erased = types.erasure(type);
        return switch (erased.getKind()) {
            case BOOLEAN -> "Z";
            case BYTE -> "B";
            case CHAR -> "C";
            case SHORT -> "S";
            case INT -> "I";
            case LONG -> "J";
            case FLOAT -> "F";
            case DOUBLE -> "D";
            case VOID -> "V";
            case ARRAY -> {
                String part = descriptor(((ArrayType) erased).getComponentType());
                yield part == null ? null : "[" + part;
            }
            case DECLARED -> "L" + elements.getBinaryName((TypeElement) types.asElement(erased))
                        .toString().replace('.', '/') + ";";
            default -> null;
        };
    }

    // Keep possible bodies separate from the compile-time declaration. Index
    // concrete receivers once, including implementors that inherit their body.
    private final Map<TypeElement,List<TypeElement>> receivers = new HashMap<>();
    private record Dispatch(TypeElement receiver, ExecutableElement target) {}
    private final Map<Dispatch,Set<String>> bodies = new HashMap<>();

    // These hints are bounded by the indexed unit. Keep the full hierarchy
    // alongside them: public fields and public methods can have outside users.
    private record Allocation(TypeElement type, String basis) {}
    private final Set<Element> unstable = new HashSet<>();
    private final Map<VariableElement,TypeElement> arguments = new HashMap<>();

    private TypeElement allocationType(TreePath path) {
        if (!(path.getLeaf() instanceof NewClassTree created) || created.getClassBody() != null) return null;
        TypeMirror type = trees.getTypeMirror(path);
        if (type == null || type.getKind() != TypeKind.DECLARED ||
                !(types.asElement(type) instanceof TypeElement owner) || owner.getModifiers().contains(Modifier.ABSTRACT))
            return null;
        return owner;
    }

    private TreePath initializer(Element local) {
        if (local == null || unstable.contains(local)) return null;
        TreePath path = trees.getPath(local);
        if (path == null || !(path.getLeaf() instanceof VariableTree decl) || decl.getInitializer() == null)
            return null;
        return new TreePath(path, decl.getInitializer());
    }

    private Allocation allocation(TreePath path, int depth) {
        if (path == null || depth > 8) return null;
        Tree expr = path.getLeaf();
        if (expr instanceof ParenthesizedTree p)
            return allocation(new TreePath(path, p.getExpression()), depth + 1);
        if (expr instanceof IdentifierTree) {
            Element v = trees.getElement(path);
            if (v == null || unstable.contains(v)) return null;
            if (v.getKind() == ElementKind.PARAMETER && arguments.containsKey(v))
                return new Allocation(arguments.get(v), "argument");
            if (v.getKind() == ElementKind.LOCAL_VARIABLE)
                return allocation(initializer(v), depth + 1);
        }
        if (expr instanceof ArrayAccessTree slot && slot.getIndex() instanceof LiteralTree index
                && index.getValue() instanceof Integer i && i >= 0) {
            Element array = trees.getElement(new TreePath(path, slot.getExpression()));
            TreePath init = initializer(array);
            if (init != null && init.getLeaf() instanceof NewArrayTree items
                    && items.getInitializers() != null && i < items.getInitializers().size()) {
                TypeElement type = allocationType(new TreePath(init, items.getInitializers().get(i)));
                if (type != null) return new Allocation(type, "array");
            }
        }
        TypeElement type = allocationType(path);
        return type == null ? null : new Allocation(type, "local");
    }

    void collectReceivers(CompilationUnitTree unit) {
        new TreePathScanner<Void,Void>() {
            private void invalidate(ExpressionTree expr) {
                TreePath path = new TreePath(getCurrentPath(), expr);
                if (expr instanceof ArrayAccessTree slot) path = new TreePath(path, slot.getExpression());
                unstable.add(trees.getElement(path));
            }
            public Void visitAssignment(AssignmentTree node, Void unused) {
                invalidate(node.getVariable());
                return super.visitAssignment(node, unused);
            }
            public Void visitCompoundAssignment(CompoundAssignmentTree node, Void unused) {
                invalidate(node.getVariable());
                return super.visitCompoundAssignment(node, unused);
            }
            private void checkEscape(Tree node) {
                var path = getCurrentPath();
                if (path.getParentPath().getLeaf() instanceof ArrayAccessTree access && access.getExpression() == node)
                    return;
                if (trees.getElement(path) instanceof VariableElement v && v.asType().getKind() == TypeKind.ARRAY)
                    unstable.add(v);
            }
            public Void visitIdentifier(IdentifierTree node, Void unused) {
                checkEscape(node);
                return super.visitIdentifier(node, unused);
            }
            public Void visitMemberSelect(MemberSelectTree node, Void unused) {
                checkEscape(node);
                return super.visitMemberSelect(node, unused);
            }
            public Void visitMemberReference(MemberReferenceTree node, Void unused) {
                if (trees.getElement(getCurrentPath()) instanceof ExecutableElement fn)
                    unstable.addAll(fn.getParameters());
                return super.visitMemberReference(node, unused);
            }
            public Void visitMethodInvocation(MethodInvocationTree node, Void unused) {
                if (trees.getElement(getCurrentPath()) instanceof ExecutableElement fn
                        && !fn.isVarArgs() && fn.getParameters().size() == node.getArguments().size()
                        && (fn.getModifiers().contains(Modifier.STATIC) || fn.getModifiers().contains(Modifier.PRIVATE)
                            || fn.getModifiers().contains(Modifier.FINAL))
                        && method(fn) != null) {
                    for (int i = 0; i < node.getArguments().size(); i++) {
                        var parameter = fn.getParameters().get(i);
                        var type = allocationType(new TreePath(getCurrentPath(), node.getArguments().get(i)));
                        if (type == null || !arguments.computeIfAbsent(parameter, p -> type).equals(type))
                            unstable.add(parameter);
                    }
                }
                return super.visitMethodInvocation(node, unused);
            }
            public Void visitClass(ClassTree node, Void unused) {
                if (trees.getElement(getCurrentPath()) instanceof TypeElement type
                        && type.getKind().isClass() && !type.getModifiers().contains(Modifier.ABSTRACT)) {
                    var seen = new HashSet<TypeElement>();
                    var queue = new ArrayDeque<TypeMirror>();
                    queue.add(type.asType());
                    while (!queue.isEmpty()) {
                        var next = queue.remove();
                        if (next.getKind() != TypeKind.DECLARED ||
                                !(types.asElement(next) instanceof TypeElement base) || !seen.add(base)) continue;
                        if (trees.getPath(base) != null)
                            receivers.computeIfAbsent(base, k -> new ArrayList<>()).add(type);
                        queue.addAll(types.directSupertypes(next));
                    }
                }
                return super.visitClass(node, unused);
            }
        }.scan(unit, null);
    }

    TypeElement receiver(MethodInvocationTree site) {
        var select = site.getMethodSelect();
        if (select instanceof MemberSelectTree member) {
            var expression = new TreePath(new TreePath(getCurrentPath(), select), member.getExpression());
            TypeMirror type = trees.getTypeMirror(expression);
            if (type != null && (type.getKind() == TypeKind.DECLARED || type.getKind() == TypeKind.TYPEVAR)
                    && types.asElement(types.erasure(type)) instanceof TypeElement t) return t;
        } else if (current != null && current.getEnclosingElement() instanceof TypeElement t) return t;
        return null;
    }

    Set<String> implementations(Dispatch call) {
        return implementations(call, receivers.getOrDefault(call.receiver, List.of()));
    }

    Set<String> implementations(Dispatch call, List<TypeElement> classes) {
        var candidates = new TreeSet<String>();
        if (classes.size() > 128) return Set.of("<limit>");
        for (var type : classes) {
            // javac can expose both a superclass implementation and an
            // interface default here. The class implementation wins per receiver.
            var defaults = new TreeSet<String>();
            boolean classMethod = false;
            for (var member : elements.getAllMembers(type)) {
                if (member instanceof ExecutableElement fn && fn.getSimpleName().equals(call.target.getSimpleName())
                        && !fn.getModifiers().contains(Modifier.ABSTRACT)
                        && (fn.equals(call.target) || elements.overrides(fn, call.target, type))) {
                    boolean isDefault = fn.getEnclosingElement().getKind().isInterface();
                    classMethod |= !isDefault;
                    String name = method(fn);
                    if (name != null) (isDefault ? defaults : candidates).add(name);
                }
            }
            if (!classMethod) candidates.addAll(defaults);
            if (candidates.size() > 32) return Set.of("<limit>");
        }
        return candidates;
    }

    void dispatch(MethodInvocationTree site, ExecutableElement target) {
        var mods = target.getModifiers();
        if (mods.contains(Modifier.STATIC) || mods.contains(Modifier.PRIVATE) || mods.contains(Modifier.FINAL)
                || !(target.getEnclosingElement() instanceof TypeElement owner)) return;
        if (site.getMethodSelect() instanceof MemberSelectTree member) {
            var expr = member.getExpression();
            if (expr instanceof IdentifierTree id && id.getName().contentEquals("super")
                    || expr instanceof MemberSelectTree s && s.getIdentifier().contentEquals("super")) return;
        }
        TypeElement type = receiver(site);
        if (type == null || !types.isSubtype(types.erasure(type.asType()), types.erasure(owner.asType()))) return;
        var classes = receivers.getOrDefault(type, List.of());
        if (!owner.getKind().isInterface() && classes.size() == 1 && classes.get(0).equals(type)) return;
        String from = caller();
        if (from == null) return;
        var call = new Dispatch(type, target);
        var all = bodies.computeIfAbsent(call, this::implementations);
        String key = from + "\n" + method(target);
        for (var body : all) emit(site, key, "java_dispatch", body);
        if (all.isEmpty() || all.contains("<limit>") ||
                !(site.getMethodSelect() instanceof MemberSelectTree member)) return;
        TreePath selector = new TreePath(getCurrentPath(), member);
        Allocation selected = allocation(new TreePath(selector, member.getExpression()), 0);
        if (selected == null || !classes.contains(selected.type)) return;
        var narrowed = implementations(call, List.of(selected.type));
        if (narrowed.size() == 1 && all.containsAll(narrowed))
            emit(site, key, "java_receiver_" + selected.basis, narrowed.iterator().next());
    }

    boolean libraryCall(MethodInvocationTree site, Element symbol) {
        if (libraries.isEmpty() || !(symbol instanceof ExecutableElement target)
                || target.getKind() != ElementKind.METHOD || trees.getPath(target) != null
                || !(target.getEnclosingElement() instanceof TypeElement owner)) return false;
        // Compiler-generated owners such as the array clone pseudo-class may lack a module.
        ModuleElement module = elements.getModuleOf(owner);
        if (module == null) return false;
        String declaration = elements.getBinaryName(owner).toString();
        String binary = declaration;
        // javac emits the qualifying receiver in the symbolic reference. The
        // method may actually be declared in another JAR or a JDK supertype.
        if (site.getMethodSelect() instanceof MemberSelectTree) {
            TypeElement type = receiver(site);
            if (type != null && trees.getPath(type) == null && elements.getModuleOf(type) != null
                    && elements.getModuleOf(type).isUnnamed()
                    && types.isSubtype(types.erasure(type.asType()), types.erasure(owner.asType()))
                    && !declaration.equals("java.lang.Object"))
                binary = elements.getBinaryName(type).toString();
        }
        String digest = libraries.get(binary);
        if (digest == null) return false;
        CompilationUnitTree unit = getCurrentPath().getCompilationUnit();
        var offsets = trees.getSourcePositions();
        long start = offsets.getStartPosition(unit, site), end = offsets.getEndPosition(unit, site);
        if (start < 0 || end <= start) return false;
        // javac may supply a recovery symbol even for an ambiguous or inaccessible method.
        var failures = errors.get(unit.getSourceFile().toUri());
        if (failures != null && !failures.subSet(start, true, end, false).isEmpty()) return false;
        for (var argument : site.getArguments()) {
            TypeMirror type = trees.getTypeMirror(new TreePath(getCurrentPath(), argument));
            if (type == null || type.getKind() == TypeKind.ERROR) return false;
        }
        String result = descriptor(target.getReturnType());
        if (result == null) return false;
        var signature = new StringBuilder("(");
        for (var parameter : target.getParameters()) {
            String part = descriptor(parameter.asType());
            if (part == null) return false;
            signature.append(part);
        }
        signature.append(")").append(result);
        String from = current != null && current.getKind() == ElementKind.CONSTRUCTOR
                ? resolveMethod(current) : caller();
        if (from == null) return false;
        // On a multiline call chain the receiver starts on an earlier line.
        // The method select ends immediately after the invoked identifier.
        long methodEnd = offsets.getEndPosition(unit, site.getMethodSelect());
        long offset = methodEnd > start && methodEnd <= end ? methodEnd - 1 : start;
        String member = "#" + target.getSimpleName() + signature;
        String reference = "java-jar:" + digest + ":" + binary + member;
        emitAt(unit, offset, from, "java_external_calls", reference);
        if (!binary.equals(declaration)) {
            String prefix = libraries.containsKey(declaration)
                    ? "java-jar:" + libraries.get(declaration) + ":" : "java-platform:";
            emitAt(unit, offset, from + "\n" + reference, "java_declaration", prefix + declaration + member);
        }
        return true;
    }

    public Void visitMethodInvocation(MethodInvocationTree node, Void ignored) {
        Element symbol = trees.getElement(getCurrentPath());
        if (symbol instanceof ExecutableElement target && method(target) != null) {
            emit(node, caller(), "java_calls", method(target));
            dispatch(node, target);
            wrappedHttp(node, target);
            int count = Math.min(node.getArguments().size(), target.getParameters().size());
            for (int i=0; i<count; i++)
                flow(node.getArguments().get(i), value(target.getParameters().get(i)));
        } else if (!libraryCall(node, symbol)) {
            gap(node, symbol);
        }
        return super.visitMethodInvocation(node, ignored);
    }

    public Void visitVariable(VariableTree node, Void ignored) {
        if (trees.getElement(getCurrentPath()) instanceof VariableElement local)
            flow(node.getInitializer(), value(local));
        return super.visitVariable(node, ignored);
    }

    public Void visitReturn(ReturnTree node, Void ignored) {
        String caller = method(current);
        if (caller != null) flow(node.getExpression(), "return:" + caller);
        return super.visitReturn(node, ignored);
    }

    public static void main(String[] args) throws Exception {
        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        List<Source> files = new ArrayList<>();
        Map<URI,String> names = new HashMap<>();
        for (String row; (row = input.readLine()) != null;) {
            String[] fields = row.split("\t", -1);
            String name = decode(fields[0]);
            Source src = new Source(name, decode(fields[1]));
            names.put(src.toUri(), name);
            files.add(src);
        }
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        try (var manager = compiler.getStandardFileManager(null, Locale.ROOT, StandardCharsets.UTF_8)) {
            var classpath = Arrays.stream(args).map(File::new).toList();
            manager.setLocation(StandardLocation.CLASS_PATH, classpath);
            manager.setLocation(StandardLocation.SOURCE_PATH, List.of());
            Map<URI,NavigableSet<Long>> errors = new HashMap<>();
            DiagnosticListener<JavaFileObject> listener = d -> {
                if (!classpath.isEmpty() && d.getKind() == Diagnostic.Kind.ERROR && d.getSource() != null)
                    errors.computeIfAbsent(d.getSource().toUri(), key -> new TreeSet<>()).add(d.getPosition());
            };
            var options = new ArrayList<>(List.of("-proc:none", "-implicit:none"));
            if (!classpath.isEmpty()) options.addAll(List.of("-Xmaxerrs", "0"));
            var task = (JavacTask) compiler.getTask(null, manager, listener, options, null, files);
            // Identify the current source only. Never return compiler facts from
            // a failed task. A possible retry starts in a new JVM.
            class ActiveSource implements TaskListener {
                String path;
                public void started(TaskEvent event) {
                    if (event.getKind() == TaskEvent.Kind.ANALYZE)
                        path = names.get(event.getSourceFile().toUri());
                }
                public void finished(TaskEvent event) {
                    if (event.getKind() == TaskEvent.Kind.ANALYZE) path = null;
                }
            }
            var active = new ActiveSource();
            task.addTaskListener(active);
            var units = task.parse();
            try {
                task.analyze();
            } catch (IllegalStateException failure) {
                // Some JDKs crash in Types.sideCast on incomplete classpaths.
                // Never scan a partially attributed tree or suppress unrelated failures.
                Throwable cause = failure.getCause();
                if (!(cause instanceof NullPointerException) || Arrays.stream(cause.getStackTrace())
                        .noneMatch(frame -> frame.getClassName().equals("com.sun.tools.javac.code.Types")
                                && frame.getMethodName().equals("sideCast"))) throw failure;
                boolean cast = Arrays.stream(cause.getStackTrace()).anyMatch(frame ->
                        frame.getClassName().equals("com.sun.tools.javac.comp.Attr")
                        && frame.getMethodName().equals("visitTypeCast"));
                System.out.println("attribution_failed" +
                        (cast && active.path != null ? "\t" + encode(active.path) : ""));
                return;
            }
            var scanner = new AnalyzeJava(task, names);
            scanner.errors.putAll(errors);
            for (File file : classpath) {
                String digest = file.getName().substring(0, 64);
                try (var jar = new java.util.zip.ZipFile(file)) {
                    jar.stream().map(entry -> entry.getName()).forEach(name -> {
                        String binary = name.substring(0, name.length() - 6).replace('/', '.');
                        scanner.libraries.put(binary, digest);
                    });
                }
            }
            for (var unit : units) scanner.collectReceivers(unit);
            for (var unit : units) {
                scanner.gaps = 0;
                scanner.scan(unit, null);
                if (scanner.gaps > 0)
                    System.out.println("gaps\t"+encode(names.get(unit.getSourceFile().toUri()))+"\t"+scanner.gaps);
            }
        }
    }
}
