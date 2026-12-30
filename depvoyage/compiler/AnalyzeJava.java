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
            e -> e.getKind() == fn.getKind() && e.getSimpleName().equals(fn.getSimpleName())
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
        if (from == null || to == null || start < 0) return;
        // Recursion is a real call site even though it adds no traversal destination.
        if (from.equals(to) && !relation.equals("java_calls")) return;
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
        if (current != null && current.getKind() == ElementKind.CONSTRUCTOR)
            return methods.computeIfAbsent(current, this::resolveMethod);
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
    // Source metadata only. Do not load Spring or reflect on application classes.
    private final Spring spring = new Spring();

    private final class Spring {
        private static final String CONTEXT = "org.springframework.context.annotation.";
        private static final String STEREO = "org.springframework.stereotype.";
        private static final String WIRE = "org.springframework.beans.factory.annotation.";
        private static final String CONDITION = "org.springframework.boot.autoconfigure.condition.";
        private static final String UNKNOWN = "<unknown>";
        private final Map<String,String> recognized = Map.ofEntries(
            Map.entry("Service", STEREO), Map.entry("Repository", STEREO), Map.entry("Component", STEREO),
            Map.entry("Controller", STEREO), Map.entry("RestController", "org.springframework.web.bind.annotation."),
            Map.entry("Configuration", CONTEXT), Map.entry("Import", CONTEXT),
            Map.entry("Bean", CONTEXT), Map.entry("Primary", CONTEXT),
            Map.entry("Profile", CONTEXT), Map.entry("Value", WIRE), Map.entry("Autowired", WIRE), Map.entry("Qualifier", WIRE),
            Map.entry("EnableConfigurationProperties", "org.springframework.boot.context.properties."),
            Map.entry("ConfigurationProperties", "org.springframework.boot.context.properties."),
            Map.entry("SpringBootApplication", "org.springframework.boot.autoconfigure."),
            Map.entry("ConditionalOnBean", CONDITION), Map.entry("ConditionalOnMissingBean", CONDITION),
            Map.entry("ConditionalOnClass", CONDITION), Map.entry("ConditionalOnProperty", CONDITION));
        private final Set<String> components = Set.of("Service", "Component", "Controller", "Repository",
                "RestController", "Configuration", "SpringBootApplication");
        private final Map<CompilationUnitTree,Set<String>> imports = new IdentityHashMap<>();
        private final Map<String,String> properties = new HashMap<>();
        private Set<String> profiles = Set.of();
        private final Map<String,Map<String,Set<String>>> factories = new HashMap<>();

        // A complete list for one class can settle conditional siblings. Ignore
        // unknown or overloaded entries rather than guessing an overload.
        private Set<String> inventory(TreePath path, ClassTree node, TypeElement type) {
            if (factories.isEmpty()) return null;
            var file = names.get(path.getCompilationUnit().getSourceFile().toUri());
            var observed = factories.getOrDefault(file, Map.of()).get(elements.getBinaryName(type).toString());
            if (observed == null) return null;
            var remaining = new HashSet<>(observed);
            for (var member : node.getMembers()) {
                if (!(member instanceof MethodTree method)) continue;
                String name = method.getName().toString();
                if (!observed.contains(name)) continue;
                var attrs = tags(new TreePath(path, method), method.getModifiers());
                if (!remaining.remove(name) || !attrs.containsKey("Bean") || condition(attrs) == Active.NO)
                    return null;
            }
            return remaining.isEmpty() ? observed : null;
        }

        private String annotation(TreePath path, AnnotationTree annotation) {
            String name = annotation.getAnnotationType().toString();
            String simple = name.substring(name.lastIndexOf('.') + 1);
            if (simple.startsWith("Conditional") && !simple.equals("ConditionalOnProperty")
                    && (!closed || !recognized.containsKey(simple))) return "Conditional";
            String pkg = recognized.get(simple);
            boolean inject = simple.equals("Inject") || simple.equals("Named");
            if (pkg == null && !inject) return "";
            var unit = path.getCompilationUnit();
            var symbol = trees.getElement(new TreePath(new TreePath(path, annotation), annotation.getAnnotationType()));
            if (symbol instanceof TypeElement type && type.asType().getKind() == TypeKind.DECLARED)
                name = type.getQualifiedName().toString();
            if (name.equals(simple)) {
                var available = imports.computeIfAbsent(unit, u -> {
                    var result = new HashSet<String>();
                    for (var item : u.getImports())
                        if (!item.isStatic()) result.add(item.getQualifiedIdentifier().toString());
                    return result;
                });
                for (String entry : available)
                    if (entry.endsWith("." + simple)) { name = entry; break; }
                if (name.equals(simple)) {
                    if (inject && (available.contains("javax.inject.*") || available.contains("jakarta.inject.*")))
                        return simple;
                    if (!inject && available.contains(pkg + "*")) return simple;
                    if (simple.startsWith("ConditionalOn")) return "Conditional";
                    return "";
                }
            }
            if (inject) return name.equals("javax.inject." + simple) || name.equals("jakarta.inject." + simple)
                    ? simple : "";
            return name.equals(pkg + simple) ? simple : simple.startsWith("ConditionalOn") ? "Conditional" : "";
        }

        // Source-only constant lookup applies to property conditions, never to arbitrary bean names.
        private final Map<AnnotationTree,TreePath> propertyPaths = new IdentityHashMap<>();

        private Object literal(AnnotationTree a, ExpressionTree item) {
            if (item instanceof LiteralTree token) return token.getValue();
            var path = propertyPaths.get(a);
            if (path == null) return null;
            if (closed && item instanceof BinaryTree sum && item.getKind() == Tree.Kind.PLUS
                    && !(sum.getLeftOperand() instanceof BinaryTree) && !(sum.getRightOperand() instanceof BinaryTree)) {
                var left = literal(a, sum.getLeftOperand());
                var right = literal(a, sum.getRightOperand());
                if (left instanceof String l && right instanceof String r) return l + r;
                return null;
            }
            if (!(item instanceof MemberSelectTree || item instanceof IdentifierTree)) return null;
            var ref = TreePath.getPath(path, item);
            if (ref != null && trees.getElement(ref) instanceof VariableElement v && trees.getPath(v) != null
                    && v.getModifiers().containsAll(Set.of(Modifier.STATIC, Modifier.FINAL))) {
                Object value = v.getConstantValue();
                if (value instanceof String || value instanceof Boolean) return value;
            }
            return null;
        }

        // Non-literal arguments must not turn into unqualified, unconditional defaults.
        private List<String> values(AnnotationTree a, String key) {
            if (a == null) return List.of();
            for (var arg : a.getArguments()) {
                String attr = "value";
                if (arg instanceof AssignmentTree assign) {
                    attr = assign.getVariable().toString();
                    arg = assign.getExpression();
                }
                if (!attr.equals(key)) continue;
                var items = arg instanceof NewArrayTree array ? array.getInitializers() : List.of(arg);
                if (items == null) return List.of(UNKNOWN);
                var result = new ArrayList<String>();
                for (var item : items) {
                    Object value = literal(a, item);
                    if (value == null) return List.of(UNKNOWN);
                    result.add(value.toString());
                }
                return result;
            }
            return List.of();
        }

        private String scalar(AnnotationTree a, String key, String fallback) {
            var items = values(a, key);
            return items.isEmpty() ? fallback : items.size() == 1 ? items.get(0) : UNKNOWN;
        }

        private enum Active { YES, NO, UNKNOWN }
        private boolean closed;
        private record Gate(TreePath path, boolean missing) {}
        private final Map<AnnotationTree, Gate> gates = new IdentityHashMap<>();
        private final Map<AnnotationTree, Active> decisions = new IdentityHashMap<>();
        private final Set<String> requiredTypes = new HashSet<>();
        private final Map<Element,Set<Element>> later = new HashMap<>();

        private String qualified(TreePath path, Tree use) {
            var ref = TreePath.getPath(path, use);
            if (ref != null && trees.getElement(ref) instanceof TypeElement type
                    && type.asType().getKind() == TypeKind.DECLARED)
                return type.getQualifiedName().toString();
            String name = use.toString();
            if (name.contains(".")) return name;
            for (var item : path.getCompilationUnit().getImports()) {
                String target = item.getQualifiedIdentifier().toString();
                if (!item.isStatic() && target.endsWith("." + name)) return target;
            }
            return "";
        }

        private boolean importedType(TreePath path, Tree use, String target) {
            return use != null && qualified(path, use).equals(target);
        }

        // Only literal class lists and the current-context search option are modeled.
        private List<Tree> classArgs(AnnotationTree a, boolean search) {
            var result = new ArrayList<Tree>();
            for (var arg : a.getArguments()) {
                if (arg instanceof AssignmentTree pair) {
                    if (search && pair.getVariable().toString().equals("search")
                            && pair.getExpression().toString().equals("SearchStrategy.CURRENT")) continue;
                    if (!pair.getVariable().toString().equals("value")) return null;
                    arg = pair.getExpression();
                }
                var items = arg instanceof NewArrayTree array ? array.getInitializers() : List.of(arg);
                if (items == null || items.isEmpty()) return null;
                for (var item : items) {
                    if (!(item instanceof MemberSelectTree m) || !m.getIdentifier().contentEquals("class"))
                        return null;
                    result.add(m.getExpression());
                }
            }
            return result;
        }

        private Active classGate(TreePath path, AnnotationTree a) {
            var args = classArgs(a, false);
            if (args == null || args.isEmpty()) return Active.UNKNOWN;
            for (var arg : args) {
                var site = TreePath.getPath(path, arg);
                if (site != null && trees.getElement(site) instanceof TypeElement t
                        && t.asType().getKind() == TypeKind.DECLARED) continue;
                // A direct supertype is a build requirement. Imports alone are insufficient.
                if (!requiredTypes.contains(qualified(path,arg))) return Active.UNKNOWN;
            }
            return Active.YES;
        }

        private Active nestedGate(TreePath path, AnnotationTree a) {
            var args = classArgs(a, false);
            if (args == null || args.size() != 1) return Active.UNKNOWN;
            var ref = TreePath.getPath(path, args.get(0));
            if (ref == null || !(trees.getElement(ref) instanceof TypeElement type)) return Active.UNKNOWN;
            var def = trees.getPath(type);
            if (def == null || !(def.getLeaf() instanceof ClassTree node)
                    || !importedType(def, node.getExtendsClause(), CONDITION + "AllNestedConditions")
                    || !node.getModifiers().getAnnotations().isEmpty()) return Active.UNKNOWN;
            var state = Active.YES;
            int count = 0;
            for (var member : node.getMembers()) {
                if (member instanceof MethodTree ctor && ctor.getReturnType() == null && ctor.getBody() != null
                        && ctor.getParameters().isEmpty() && ctor.getBody().getStatements().size() == 1
                        && ctor.getBody().getStatements().get(0).toString().equals("super(ConfigurationPhase.REGISTER_BEAN);"))
                    continue;
                if (!(member instanceof ClassTree child) || child.getModifiers().getAnnotations().size()!=1
                        || !child.getModifiers().getFlags().contains(Modifier.STATIC)
                        || child.getExtendsClause()!=null || !child.getImplementsClause().isEmpty()) return Active.UNKNOWN;
                var nested = new TreePath(def, child);
                var rule = child.getModifiers().getAnnotations().get(0);
                if (!annotation(nested,rule).equals("ConditionalOnProperty")) return Active.UNKNOWN;
                propertyPaths.put(rule,new TreePath(nested,rule));
                var result = condition(Map.of("ConditionalOnProperty",rule));
                if (result == Active.NO) return result;
                if (result == Active.UNKNOWN) state = result;
                count++;
            }
            return count == 0 ? Active.UNKNOWN : state;
        }

        private Active beanGate(AnnotationTree a, Gate gate) {
            var args = classArgs(a, true);
            if (args == null || args.size()>1) return Active.UNKNOWN;
            var path = gate.path;
            var owner = trees.getElement(path);
            TypeMirror wanted;
            if (args.isEmpty()) {
                if (!(owner instanceof ExecutableElement method)) return Active.UNKNOWN;
                wanted = method.getReturnType();
            } else {
                var ref = TreePath.getPath(path, args.get(0));
                if (ref == null) return Active.UNKNOWN;
                wanted = trees.getTypeMirror(ref);
            }
            if (wanted == null || wanted.getKind()!=TypeKind.DECLARED || owner == null) return Active.UNKNOWN;
            var config = owner instanceof TypeElement ? owner : owner.getEnclosingElement();
            boolean uncertain = false;
            for (var bean : beans) {
                if (!types.isAssignable(bean.declared, wanted)) continue;
                var provider = trees.getElement(bean.path);
                if (provider == null || provider.equals(owner)) continue;
                var group = provider instanceof TypeElement ? provider : provider.getEnclosingElement();
                // A class condition runs before its own methods are registered.
                if (group.equals(owner) || later.getOrDefault(config, Set.of()).contains(group)) continue;
                if (bean.active == Active.YES) return gate.missing ? Active.NO : Active.YES;
                uncertain = true;
            }
            return uncertain ? Active.UNKNOWN : gate.missing ? Active.YES : Active.NO;
        }

        // Evaluate a bounded fixed point over visible source definitions. Unknown
        // candidates block absence, and circular conditions cannot prove each other.
        void model(Iterable<? extends CompilationUnitTree> units) {
            closed = true;
            var classes = new LinkedHashMap<TypeElement,TreePath>();
            for (var unit : units) new TreePathScanner<Void,Void>() {
                public Void visitClass(ClassTree node, Void unused) {
                    var path = getCurrentPath();
                    if (trees.getElement(path) instanceof TypeElement t && t.getKind().isClass()
                            && !t.getModifiers().contains(Modifier.ABSTRACT)
                            && (t.getNestingKind()==NestingKind.TOP_LEVEL || t.getNestingKind()==NestingKind.MEMBER)) {
                        classes.put(t,path);
                        if (node.getExtendsClause()!=null) requiredTypes.add(qualified(path,node.getExtendsClause()));
                        for (var item:node.getImplementsClause()) requiredTypes.add(qualified(path,item));
                    }
                    return super.visitClass(node,unused);
                }
            }.scan(unit,null);
            requiredTypes.remove("");
            Map<Element,List<Element>> importsByClass = new HashMap<>();
            for (var entry:classes.entrySet()) {
                var path = entry.getValue();
                var node = (ClassTree)path.getLeaf();
                for (var ann:node.getModifiers().getAnnotations()) {
                    if (!annotation(path,ann).equals("Import")) continue;
                    var args = classArgs(ann,false);
                    if (args==null) continue;
                    for (var arg:args) {
                        var site = TreePath.getPath(path,arg);
                        if (site!=null && trees.getElement(site) instanceof TypeElement t && classes.containsKey(t))
                            importsByClass.computeIfAbsent(entry.getKey(),k->new ArrayList<>()).add(t);
                    }
                }
            }
            // Nested imports in an earlier branch precede later direct siblings.
            for (var siblings:importsByClass.values()) {
                if (siblings.size()>128) continue;
                for (int i=0;i+1<siblings.size();i++) {
                    var seen = new HashSet<Element>();
                    var queue = new ArrayDeque<Element>();
                    queue.add(siblings.get(i));
                    while (!queue.isEmpty() && seen.size()<256) {
                        var item = queue.remove();
                        if (!seen.add(item)) continue;
                        later.computeIfAbsent(item,k->new HashSet<>()).addAll(siblings.subList(i+1,siblings.size()));
                        queue.addAll(importsByClass.getOrDefault(item,List.of()));
                    }
                }
            }
            for (int pass=0;pass<8;pass++) {
                for (var unit:units) collectImports(new TreePath(unit),unit.getTypeDecls());
                classes.forEach((t,path)->collect(path,(ClassTree)path.getLeaf(),t));
                registerProperties();
                var updates = new IdentityHashMap<AnnotationTree,Active>();
                gates.forEach((annotation,gate)->updates.put(annotation, beanGate(annotation,gate)));
                beans.clear(); points.clear(); enabledProperties.clear(); propertiesTypes.clear(); imported.clear();
                if (updates.entrySet().stream().allMatch(e->decisions.getOrDefault(e.getKey(),Active.UNKNOWN)==e.getValue()))
                    return;
                decisions.putAll(updates);
            }
            gates.keySet().forEach(a->decisions.put(a,Active.UNKNOWN));
        }
        private Active profileMatch(String expression) {
            return profileMatch(expression.trim(), 0);
        }
        private Active profileMatch(String text, int depth) {
            if (depth > 12 || text.isEmpty() || text.length() > 512) return Active.UNKNOWN;
            int level = 0, start = 0;
            char op = 0;
            var parts = new ArrayList<String>();
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (c == '(') level++;
                else if (c == ')') {
                    if (--level < 0) return Active.UNKNOWN;
                } else if (level == 0 && (c == '&' || c == '|')) {
                    if (op != 0 && op != c) return Active.UNKNOWN;
                    op = c;
                    parts.add(text.substring(start, i));
                    start = i + 1;
                }
            }
            if (level != 0) return Active.UNKNOWN;
            if (op != 0) {
                parts.add(text.substring(start));
                boolean result = op == '&';
                for (String part : parts) {
                    Active state = profileMatch(part.trim(), depth + 1);
                    if (state == Active.UNKNOWN) return state;
                    if (op == '&') result &= state == Active.YES;
                    else result |= state == Active.YES;
                }
                return result ? Active.YES : Active.NO;
            }
            if (text.startsWith("!")) {
                Active state = profileMatch(text.substring(1).trim(), depth + 1);
                if (state == Active.UNKNOWN) return state;
                return state == Active.YES ? Active.NO : Active.YES;
            }
            if (text.startsWith("(") && text.endsWith(")"))
                return profileMatch(text.substring(1, text.length()-1).trim(), depth + 1);
            if (!text.matches("[a-zA-Z0-9_.-]+")) return Active.UNKNOWN;
            return profiles.contains(text) ? Active.YES : Active.NO;
        }
        private Active condition(Map<String,AnnotationTree> tags) {
            boolean uncertain = tags.containsKey("Conditional");
            if (closed) {
                for (var key : List.of("ConditionalOnBean", "ConditionalOnMissingBean",
                                       "ConditionalOnClass", "NestedConditions")) {
                    var annotation = tags.get(key);
                    if (annotation == null) continue;
                    var state = decisions.getOrDefault(annotation, Active.UNKNOWN);
                    if (state == Active.NO) return state;
                    if (state == Active.UNKNOWN) uncertain = true;
                }
            }
            if (tags.containsKey("Profile")) {
                var options = values(tags.get("Profile"), "value");
                if (profiles.isEmpty() || options.isEmpty() ||
                    options.stream().anyMatch(s -> profileMatch(s) == Active.UNKNOWN))
                    uncertain = true;
                else if (options.stream().noneMatch(s -> profileMatch(s) == Active.YES))
                    return Active.NO;
            }
            var rule = tags.get("ConditionalOnProperty");
            if (rule != null) {
                var keys = values(rule, "name");
                if (keys.isEmpty()) keys = values(rule, "value");
                String prefix = scalar(rule, "prefix", "");
                if (!prefix.isEmpty() && !prefix.endsWith(".")) prefix += ".";
                String expected = scalar(rule, "havingValue", "");
                String missing = scalar(rule, "matchIfMissing", "false");
                if (keys.isEmpty() || expected.equals(UNKNOWN) || expected.contains("${") || missing.equals(UNKNOWN))
                    return Active.UNKNOWN;
                for (String key : keys) {
                    if (key.equals(UNKNOWN) || prefix.contains(UNKNOWN) || key.contains("${") || prefix.contains("${"))
                        return Active.UNKNOWN;
                    if (!closed && !properties.containsKey(prefix + key)) { uncertain = true; continue; }
                    String actual = properties.get(prefix + key);
                    boolean matches = actual == null ? missing.equals("true") :
                            expected.isEmpty() ? !actual.equalsIgnoreCase("false") : actual.equalsIgnoreCase(expected);
                    if (!matches) return Active.NO;
                }
            }
            return uncertain ? Active.UNKNOWN : Active.YES;
        }

        // Unwrap only a source-declared runtime marker with exactly one property rule.
        // Alias attributes, additional conditions and unresolved types remain unknown.
        private AnnotationTree marker(TreePath path, AnnotationTree use) {
            if (!use.getArguments().isEmpty()) return null;
            var symbol = trees.getElement(new TreePath(new TreePath(path, use), use.getAnnotationType()));
            if (!(symbol instanceof TypeElement type) || type.getKind() != ElementKind.ANNOTATION_TYPE)
                return null;
            var definition = trees.getPath(type);
            if (definition == null || !(definition.getLeaf() instanceof ClassTree declaration)
                    || !declaration.getMembers().isEmpty()) return null;
            boolean retained = type.getAnnotationMirrors().stream()
                    .filter(m -> m.getAnnotationType().toString().equals("java.lang.annotation.Retention"))
                    .flatMap(m -> m.getElementValues().values().stream())
                    .anyMatch(v -> v.getValue() instanceof VariableElement e && e.getSimpleName().contentEquals("RUNTIME"));
            if (!retained) return null;
            AnnotationTree property = null;
            for (var meta : declaration.getModifiers().getAnnotations()) {
                if (annotation(definition, meta).equals("ConditionalOnProperty") && property == null)
                    property = meta;
                else {
                    var tag = trees.getElement(new TreePath(new TreePath(definition, meta), meta.getAnnotationType()));
                    if (!(tag instanceof TypeElement target) || !Set.of("java.lang.annotation.Target",
                            "java.lang.annotation.Retention", "java.lang.annotation.Documented")
                            .contains(target.getQualifiedName().toString())) return null;
                }
            }
            if (property != null) propertyPaths.put(property, new TreePath(definition, property));
            return property;
        }

        private Map<String,AnnotationTree> tags(TreePath path, ModifiersTree mods) {
            var result = new HashMap<String,AnnotationTree>();
            for (var a : mods.getAnnotations()) {
                String key = annotation(path, a);
                if (key.equals("ConditionalOnProperty")) propertyPaths.put(a, new TreePath(path, a));
                if (closed && key.equals("ConditionalOnClass"))
                    decisions.computeIfAbsent(a, k -> classGate(path, k));
                if (closed && (key.equals("ConditionalOnBean") || key.equals("ConditionalOnMissingBean")))
                    gates.put(a, new Gate(path, key.equals("ConditionalOnMissingBean")));
                if (closed && key.equals("Conditional") && importedType(path, a.getAnnotationType(), CONTEXT + "Conditional")) {
                    key = "NestedConditions";
                    if (!decisions.containsKey(a)) decisions.put(a, nestedGate(path, a));
                }
                if (key.equals("Conditional")) {
                    var property = marker(path, a);
                    if (property != null) {
                        key = "ConditionalOnProperty";
                        a = property;
                    }
                }
                if (!key.isEmpty() && result.put(key, a) != null) result.put("Conditional", a);
            }
            return result;
        }

        private record Bean(TypeMirror declared, TypeElement concrete, TreePath path, List<String> names,
                            String qualifier, boolean primary, Active active) {}
        private record Point(String kind, TreePath path, TypeMirror type, String qualifier, Active active) {}
        private final List<Bean> beans = new ArrayList<>();
        private final Map<Element,Point> points = new HashMap<>();
        private final Map<Element,Element> assigned = new HashMap<>();
        private final Set<Element> rewritten = new HashSet<>();
        private final Map<TypeElement,Integer> allocations = new HashMap<>();
        private final Map<ExecutableElement,Map<Element,Element>> constructorWrites = new HashMap<>();
        private final Set<Element> unsafeWrites = new HashSet<>();

        // Track straight-line constructor assignments independently for each overload.
        // Only the constructor selected by javac for the single allocation can supply a field.
        private void rememberWrite(VariableElement field, TreePath path) {
            if (field.getModifiers().contains(Modifier.STATIC)) return;
            var statement = path.getParentPath();
            var block = statement.getParentPath();
            if (path.getLeaf() instanceof AssignmentTree set && set.getExpression() instanceof IdentifierTree
                    && (set.getVariable() instanceof IdentifierTree
                        || set.getVariable() instanceof MemberSelectTree member && member.getExpression().toString().equals("this"))
                    && statement.getLeaf() instanceof ExpressionStatementTree
                    && block != null && block.getLeaf() instanceof BlockTree
                    && block.getParentPath() != null && block.getParentPath().getLeaf() instanceof MethodTree
                    && trees.getElement(block.getParentPath()) instanceof ExecutableElement ctor
                    && ctor.getKind() == ElementKind.CONSTRUCTOR
                    && ctor.getEnclosingElement().equals(field.getEnclosingElement())) {
                var param = trees.getElement(new TreePath(path, set.getExpression()));
                if (ctor.getParameters().contains(param)
                        && constructorWrites.computeIfAbsent(ctor, k -> new HashMap<>()).put(field, param) == null)
                    return;
            }
            unsafeWrites.add(field);
        }

        // A non-component built by a direct @Bean return can receive the factory
        // parameter through its constructor. The factory remains the injection site.
        void forwardFactories() {
            Map<Element,Integer> counts = new HashMap<>();
            for (var bean : beans) {
                var declared = types.asElement(bean.declared);
                counts.merge(declared, 1, Integer::sum);
                if (bean.concrete != null && !bean.concrete.equals(declared))
                    counts.merge(bean.concrete, 1, Integer::sum);
            }
            for (var bean : beans) {
                if (bean.concrete == null || !(bean.path.getLeaf() instanceof MethodTree factory)
                        || allocations.getOrDefault(bean.concrete, 0) != 1
                        || counts.getOrDefault(bean.concrete, 0) != 1) continue;
                var ret = (ReturnTree)factory.getBody().getStatements().get(0);
                if (!(ret.getExpression() instanceof NewClassTree call)) continue;
                var creation = TreePath.getPath(bean.path, call);
                if (!(trees.getElement(creation) instanceof ExecutableElement ctor)
                        || ctor.isVarArgs() || !ctor.getEnclosingElement().equals(bean.concrete)
                        || call.getArguments().size() != ctor.getParameters().size()) continue;
                for (var write : constructorWrites.getOrDefault(ctor, Map.of()).entrySet()) {
                    var field = write.getKey();
                    var param = write.getValue();
                    if (unsafeWrites.contains(field) || points.containsKey(field) || assigned.containsKey(field)
                            || unstable.contains(param)) continue;
                    var argument = call.getArguments().get(ctor.getParameters().indexOf(param));
                    if (!(argument instanceof IdentifierTree)) continue;
                    var input = trees.getElement(new TreePath(creation, argument));
                    var point = points.get(input);
                    if (point != null && point.kind.equals("factory") && point.path.getParentPath().getLeaf() == factory
                            && types.isSameType(point.type, param.asType()) && types.isSameType(point.type, field.asType()))
                        assigned.put(field, input);
                }
            }
        }

        private String qualifier(Map<String,AnnotationTree> tags) {
            var tag = tags.getOrDefault("Qualifier", tags.get("Named"));
            if (tag == null) return "";
            String value = scalar(tag, "value", UNKNOWN);
            return value.matches("[\\w.$-]{1,160}") ? value : UNKNOWN;
        }

        private void register(TreePath path, TypeMirror type, TypeElement concrete, String fallback,
                              AnnotationTree tag, Map<String,AnnotationTree> tags, Active active) {
            if (active == Active.NO || type.getKind() != TypeKind.DECLARED) return;
            var names = values(tag, "name");
            if (names.isEmpty()) names = values(tag, "value");
            if (names.isEmpty() || names.equals(List.of(""))) names = List.of(fallback);
            String q = qualifier(tags);
            if (q.equals(UNKNOWN) || names.stream().anyMatch(n -> !n.matches("[\\w.$-]{1,160}")))
                active = Active.UNKNOWN;
            beans.add(new Bean(type, concrete, path, names, q, tags.containsKey("Primary"), active));
        }

        private boolean inject(Map<String,AnnotationTree> tags) {
            return tags.containsKey("Autowired") || tags.containsKey("Inject");
        }

        private void point(TreePath path, String kind, Map<String,AnnotationTree> tags, Active active) {
            if (tags.containsKey("Value") || !(trees.getElement(path) instanceof VariableElement v)
                    || v.asType().getKind() != TypeKind.DECLARED
                    || v.getModifiers().contains(Modifier.STATIC) || active == Active.NO) return;
            points.put(v, new Point(kind, path, v.asType(), qualifier(tags), active));
        }

        // A properties type is a bean only when explicitly enabled in this unit.
        private final Map<TypeElement,Active> enabledProperties = new HashMap<>();
        private final Map<TypeElement,TreePath> propertiesTypes = new LinkedHashMap<>();

        private final Map<TypeElement,Active> imported = new HashMap<>();

        private void enable(TreePath path, AnnotationTree annotation, Active active, Map<TypeElement,Active> targets) {
            for (var arg : annotation.getArguments()) {
                ExpressionTree value = arg instanceof AssignmentTree pair ? pair.getExpression() : arg;
                var items = value instanceof NewArrayTree array ? array.getInitializers() : List.of(value);
                if (items == null) continue;
                for (var item : items) {
                    if (!(item instanceof MemberSelectTree ref) || !ref.getIdentifier().contentEquals("class")) continue;
                    TreePath type = TreePath.getPath(new TreePath(path, annotation), ref.getExpression());
                    if (type != null && trees.getElement(type) instanceof TypeElement target)
                        targets.merge(target, active, (a,b) -> a == Active.YES ? a : b);
                }
            }
        }

        // Collect direct imports before registering beans so source order cannot select a provider.
        // A configuration can still be scanned independently. An inactive import alone therefore
        // makes its availability unknown, rather than selecting a different provider by elimination.
        void collectImports(TreePath parent, List<? extends Tree> members) {
            for (var member : members) {
                if (!(member instanceof ClassTree node) || node.getKind() != Tree.Kind.CLASS) continue;
                var path = new TreePath(parent, node);
                var mods = node.getModifiers();
                if (mods.getAnnotations().stream().anyMatch(a -> annotation(path, a).equals("Import"))) {
                    var labels = tags(path, mods);
                    if (labels.keySet().stream().anyMatch(components::contains))
                        enable(path, labels.get("Import"), condition(labels), imported);
                }
                collectImports(path, node.getMembers());
            }
        }

        void registerProperties() {
            propertiesTypes.forEach((type, path) -> {
                var active = enabledProperties.get(type);
                if (active == null) return;
                var attrs = tags(path, ((ClassTree)path.getLeaf()).getModifiers());
                var config = attrs.get("ConfigurationProperties");
                String prefix = scalar(config, "prefix", scalar(config, "value", ""));
                String name = (prefix.isEmpty() ? "" : prefix + "-") + elements.getBinaryName(type);
                register(path, type.asType(), type, name, null, attrs, active);
            });
        }

        void collect(TreePath path, ClassTree node, TypeElement type) {
            if (node.getModifiers().getAnnotations().isEmpty() || type.getNestingKind() == NestingKind.LOCAL
                    || type.getNestingKind() == NestingKind.ANONYMOUS) return;
            var labels = tags(path, node.getModifiers());
            if (labels.containsKey("ConfigurationProperties")) propertiesTypes.put(type, path);
            var component = labels.keySet().stream().filter(components::contains).sorted().findFirst();
            if (component.isEmpty()) return;
            var active = condition(labels);
            if (active == Active.NO) return;
            if (imported.getOrDefault(type, Active.YES) != Active.YES) active = Active.UNKNOWN;
            if (labels.containsKey("EnableConfigurationProperties"))
                enable(path, labels.get("EnableConfigurationProperties"), active, enabledProperties);
            String name = type.getSimpleName().toString();
            if (name.isEmpty()) return;
            if (name.length() < 2 || !Character.isUpperCase(name.charAt(1)))
                name = Character.toLowerCase(name.charAt(0)) + name.substring(1);
            register(path, type.asType(), type, name, labels.get(component.get()), labels, active);
            var observed = inventory(path, node, type);
            long constructors = node.getMembers().stream()
                .filter(t -> t instanceof MethodTree m && m.getReturnType() == null).count();
            long annotated = constructors > 1 ? node.getMembers().stream()
                .filter(t -> t instanceof MethodTree m && m.getReturnType() == null
                        && inject(tags(new TreePath(path, m), m.getModifiers()))).count() : 0;
            for (var member : node.getMembers()) {
                var child = new TreePath(path, member);
                if (member instanceof VariableTree field) {
                    var attrs = tags(child, field.getModifiers());
                    if (inject(attrs) && !field.getModifiers().getFlags().contains(Modifier.FINAL))
                        point(child, "field", attrs, active);
                } else if (member instanceof MethodTree method) {
                    var attrs = tags(child, method.getModifiers());
                    boolean factory = attrs.containsKey("Bean");
                    boolean constructor = method.getReturnType() == null;
                    if (constructor && annotated > 1) continue;
                    if (!factory && (method.getModifiers().getFlags().contains(Modifier.STATIC)
                            || !(inject(attrs) || constructor && constructors == 1))) continue;
                    var enabled = active;
                    if (factory && trees.getElement(child) instanceof ExecutableElement fn) {
                        var tag = attrs.get("Bean");
                        String eligible = scalar(tag, "autowireCandidate", "true");
                        if (eligible.equals("false")) continue;
                        Active own = condition(attrs);
                        if (own == Active.NO) continue;
                        if (own == Active.UNKNOWN) enabled = own;
                        if (observed != null && enabled == Active.UNKNOWN) {
                            if (!observed.contains(method.getName().toString())) continue;
                            enabled = Active.YES;
                        }
                        if (!eligible.equals("true") || !scalar(tag, "defaultCandidate", "true").equals("true"))
                            enabled = Active.UNKNOWN;
                        TypeElement concrete = null;
                        var block = method.getBody();
                        if (block != null && block.getStatements().size() == 1
                                && block.getStatements().get(0) instanceof ReturnTree ret && ret.getExpression() != null)
                            concrete = allocationType(new TreePath(new TreePath(new TreePath(child, block), ret), ret.getExpression()));
                        register(child, fn.getReturnType(), concrete, method.getName().toString(),
                                attrs.get("Bean"), attrs, enabled);
                    }
                    for (var param : method.getParameters()) {
                        var variable = new TreePath(child, param);
                        point(variable, factory ? "factory" : constructor ? "constructor" : "method",
                                tags(variable, param.getModifiers()), enabled);
                    }
                }
            }
        }

        // A single straight-line assignment from an injected parameter may establish
        // a field. Any second write (including one from another method) invalidates it.
        void write(Element field, TreePath path) {
            if (!(field instanceof VariableElement f) || f.getKind() != ElementKind.FIELD) return;
            rememberWrite(f, path);
            if (!rewritten.add(field)) { assigned.remove(field); return; }
            if (!(path.getLeaf() instanceof AssignmentTree set) || !(set.getExpression() instanceof IdentifierTree)
                    || !(path.getParentPath().getLeaf() instanceof ExpressionStatementTree)) return;
            if (set.getVariable() instanceof MemberSelectTree member && !member.getExpression().toString().equals("this"))
                return;
            var block = path.getParentPath().getParentPath();
            if (block == null || !(block.getLeaf() instanceof BlockTree) || block.getParentPath() == null
                    || !(block.getParentPath().getLeaf() instanceof MethodTree)) return;
            var parameter = trees.getElement(new TreePath(path, set.getExpression()));
            if (points.containsKey(parameter) && !points.get(parameter).kind.equals("factory")
                    && !f.getModifiers().contains(Modifier.STATIC) && !points.containsKey(field))
                assigned.put(field, parameter);
        }

        private String location(TreePath path) {
            var unit = path.getCompilationUnit();
            long pos = trees.getSourcePositions().getStartPosition(unit, path.getLeaf());
            return encode(names.get(unit.getSourceFile().toUri())) + "\t" + unit.getLineMap().getLineNumber(pos);
        }

        private record Match(String status, String reason, Bean bean) {}
        private final Map<Point,Match> cache = new HashMap<>();

        // Spring treats a self reference as a fallback. Leave it out of the
        // ordinary candidates, even when a decorator is itself primary.
        private boolean selfReference(Point point, Bean bean) {
            TreePath owner = point.path.getParentPath();
            if (point.kind.equals("factory")) return owner.getLeaf() == bean.path.getLeaf();
            if (owner.getLeaf() instanceof MethodTree) owner = owner.getParentPath();
            if (owner.getLeaf() == bean.path.getLeaf()) return true;
            return bean.path.getLeaf() instanceof MethodTree factory
                    && !factory.getModifiers().getFlags().contains(Modifier.STATIC)
                    && owner.getLeaf() == bean.path.getParentPath().getLeaf();
        }

        private Match select(Point point) {
            if (point.active == Active.UNKNOWN || point.qualifier.equals(UNKNOWN))
                return new Match("conditional", "", null);
            var matches = new ArrayList<Bean>();
            boolean uncertain = false;
            for (var bean : beans) {
                if (!types.isAssignable(bean.declared, point.type) || selfReference(point, bean)) continue;
                if (!point.qualifier.isEmpty() && !bean.qualifier.equals(UNKNOWN) && !bean.names.contains(UNKNOWN)
                        && !(bean.qualifier.isEmpty() ? bean.names.contains(point.qualifier)
                                : bean.qualifier.equals(point.qualifier))) continue;
                if (bean.active == Active.UNKNOWN) {
                    if (bean.primary) return new Match("conditional", "", null);
                    uncertain = true;
                } else matches.add(bean);
            }
            // A known @Primary wins even if a non-primary candidate also starts.
            if (uncertain && matches.stream().noneMatch(b -> b.primary))
                return new Match("conditional", "", null);
            if (matches.isEmpty()) return new Match("missing", "", null);
            String reason = point.qualifier.isEmpty() ? "single" : "qualifier";
            if (matches.size() > 1 || uncertain) {
                matches.removeIf(b -> !b.primary);
                if (matches.size() != 1) return new Match("ambiguous", "", null);
                reason = point.qualifier.isEmpty() ? "primary" : "qualifier_primary";
            }
            return new Match("matched", reason, matches.get(0));
        }

        Allocation resolve(MethodInvocationTree site, String key, TreePath expression) {
            if (points.isEmpty()) return null;
            if (!(expression.getLeaf() instanceof IdentifierTree)
                    && !(expression.getLeaf() instanceof MemberSelectTree ref && ref.getExpression().toString().equals("this")))
                return null;
            Element variable = trees.getElement(expression);
            if (variable == null) return null;
            variable = assigned.getOrDefault(variable, variable);
            var point = points.get(variable);
            if (point == null || unstable.contains(variable)) return null;
            var match = cache.computeIfAbsent(point, this::select);
            var bean = match.bean;
            String info = point.kind + "\t" + location(point.path);
            if (bean != null)
                info += "\t" + match.reason + "\t" + encode(bean.names.get(0)) + "\t" + location(bean.path)
                        + "\t" + (bean.path.getLeaf() instanceof MethodTree ? "factory" :
                                propertiesTypes.containsKey(bean.concrete) && enabledProperties.containsKey(bean.concrete)
                                ? "properties" : "component")
                        + "\t" + (bean.concrete == null ? "dynamic" : "concrete");
            emit(site, key, "java_spring_" + match.status, info);
            // Suppress ordinary argument hints when injection has no unique concrete choice.
            return new Allocation(bean == null ? null : bean.concrete, "spring");
        }
    }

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
                var element = trees.getElement(path);
                unstable.add(element);
                spring.write(element, getCurrentPath());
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
            public Void visitNewClass(NewClassTree node, Void unused) {
                if (trees.getElement(getCurrentPath()) instanceof ExecutableElement ctor
                        && ctor.getEnclosingElement() instanceof TypeElement owner)
                    spring.allocations.merge(owner, 1, Integer::sum);
                return super.visitNewClass(node, unused);
            }
            public Void visitClass(ClassTree node, Void unused) {
                if (trees.getElement(getCurrentPath()) instanceof TypeElement type
                        && type.getKind().isClass() && !type.getModifiers().contains(Modifier.ABSTRACT)) {
                    spring.collect(getCurrentPath(), node, type);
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
        if (mods.contains(Modifier.STATIC) || mods.contains(Modifier.PRIVATE)
                || !(target.getEnclosingElement() instanceof TypeElement owner)) return;
        String from = caller();
        if (from == null) return;
        String key = from + "\n" + method(target);
        TreePath expression = null;
        if (site.getMethodSelect() instanceof MemberSelectTree member) {
            var expr = member.getExpression();
            expression = new TreePath(new TreePath(getCurrentPath(), member), expr);
            if (expr instanceof IdentifierTree id && id.getName().contentEquals("super")
                    || expr instanceof MemberSelectTree s && s.getIdentifier().contentEquals("super")) return;
        }
        TypeElement type = receiver(site);
        if (type == null || !types.isSubtype(types.erasure(type.asType()), types.erasure(owner.asType()))) return;
        Allocation injection = expression == null ? null : spring.resolve(site, key, expression);
        if (mods.contains(Modifier.FINAL)) return;
        var classes = receivers.getOrDefault(type, List.of());
        if (!owner.getKind().isInterface() && classes.size() == 1 && classes.get(0).equals(type)) return;
        var call = new Dispatch(type, target);
        var all = bodies.computeIfAbsent(call, this::implementations);
        for (var body : all) emit(site, key, "java_dispatch", body);
        if (all.isEmpty() || all.contains("<limit>") || expression == null) return;
        Allocation selected = injection == null ? allocation(expression, 0) : injection;
        if (selected == null || selected.type == null || !classes.contains(selected.type)) return;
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
        String from = caller();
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

    // javac can resolve a fluent method but assign its invocation an error
    // type when an argument is missing. Follow only a chain of self-returning
    // instance methods on that same local type. Never guess between overloads.
    private ExecutableElement fluentTarget(TreePath path) {
        List<TreePath> missing = new ArrayList<>();
        ExecutableElement anchor;
        while (true) {
            Element element = trees.getElement(path);
            if (element instanceof ExecutableElement fn) {
                anchor = fn;
                break;
            }
            if (!(path.getLeaf() instanceof MethodInvocationTree invocation)
                    || !(invocation.getMethodSelect() instanceof MemberSelectTree select)
                    || !(select.getExpression() instanceof MethodInvocationTree)
                    || !invocation.getTypeArguments().isEmpty() || missing.size() >= 32) return null;
            missing.add(path);
            path = new TreePath(new TreePath(path, select), select.getExpression());
        }
        if (missing.isEmpty() || method(anchor) == null || !(anchor.getEnclosingElement() instanceof TypeElement owner)
                || anchor.getModifiers().contains(Modifier.STATIC)
                || !owner.getTypeParameters().isEmpty()
                || !types.isSameType(anchor.getReturnType(), owner.asType())
                || trees.getTypeMirror(path) == null || trees.getTypeMirror(path).getKind() != TypeKind.ERROR)
            return null;
        var members = elements.getAllMembers(owner);
        for (int i = missing.size() - 1; i >= 0; i--) {
            var step = missing.get(i);
            var invocation = (MethodInvocationTree)step.getLeaf();
            var name = ((MemberSelectTree)invocation.getMethodSelect()).getIdentifier();
            ExecutableElement candidate = null;
            for (var member : members) {
                if (member instanceof ExecutableElement fn && fn.getSimpleName().equals(name)) {
                    if (candidate != null || fn.isVarArgs() || !fn.getTypeParameters().isEmpty()
                            || !fn.getModifiers().contains(Modifier.PUBLIC)
                            || fn.getModifiers().contains(Modifier.STATIC)
                            || !types.isSameType(fn.getReturnType(), owner.asType())
                            || fn.getParameters().size() != invocation.getArguments().size()
                            || method(fn) == null) return null;
                    candidate = fn;
                }
            }
            if (candidate == null) return null;
            for (int j = 0; j < invocation.getArguments().size(); j++) {
                var arg = trees.getTypeMirror(new TreePath(step, invocation.getArguments().get(j)));
                if (arg != null && arg.getKind() != TypeKind.ERROR
                        && !types.isAssignable(arg, candidate.getParameters().get(j).asType())) return null;
            }
            anchor = candidate;
        }
        return anchor;
    }

    public Void visitMethodInvocation(MethodInvocationTree node, Void ignored) {
        Element symbol = trees.getElement(getCurrentPath());
        if (symbol instanceof ExecutableElement target && method(target) != null) {
            // Mockito verifies a recorded invocation. Cite the method being
            // verified rather than the start of the verification setup.
            if (node.getMethodSelect() instanceof MemberSelectTree select
                    && select.getExpression() instanceof MethodInvocationTree receiver
                    && trees.getElement(new TreePath(new TreePath(getCurrentPath(), select), receiver))
                        instanceof ExecutableElement factory
                    && factory.getSimpleName().contentEquals("verify")
                    && factory.getEnclosingElement() instanceof TypeElement owner
                    && owner.getQualifiedName().contentEquals("org.mockito.Mockito")) {
                var unit = getCurrentPath().getCompilationUnit();
                long end = trees.getSourcePositions().getEndPosition(unit, select);
                if (end > 0) emitAt(unit, end - 1, caller(), "java_calls", method(target));
                else emit(node, caller(), "java_calls", method(target));
            } else emit(node, caller(), "java_calls", method(target));
            dispatch(node, target);
            wrappedHttp(node, target);
            int count = Math.min(node.getArguments().size(), target.getParameters().size());
            for (int i=0; i<count; i++)
                flow(node.getArguments().get(i), value(target.getParameters().get(i)));
        } else if (!libraryCall(node, symbol)) {
            var recovered = symbol instanceof ExecutableElement ? null : fluentTarget(getCurrentPath());
            if (recovered != null)
                emit(node, caller(), "java_calls", method(recovered));
            else gap(node, symbol);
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

    // Minimal test-library signatures for source-only attribution. The
    // declarations have no indexed path, so cannot become graph targets.
    static void addSignatures(JavaCompiler compiler, StandardJavaFileManager manager,
                              List<Source> files) throws Exception {
        var candidates = files.stream().filter(f -> f.body.contains("mockito")
                || f.body.contains("assertj")).toList();
        if (candidates.isEmpty()) return;
        var packages = new HashSet<String>();
        var imports = new HashSet<String>();
        var parse = (JavacTask) compiler.getTask(null, manager, diagnostic -> {},
                List.of("-proc:none"), null, candidates);
        for (var unit : parse.parse()) {
            if (unit.getPackageName() != null) packages.add(unit.getPackageName().toString());
            for (var item : unit.getImports()) imports.add(item.getQualifiedIdentifier().toString());
        }
        if (imports.contains("org.assertj.core.api.ThrowableAssert.ThrowingCallable")
                && !packages.contains("org.assertj.core.api")) {
            files.add(new Source("__signatures__/ThrowableAssert.java",
                    "package org.assertj.core.api; public class ThrowableAssert {"
                    + " public interface ThrowingCallable { void call() throws Throwable; } }"));
        }
        if ((imports.contains("org.mockito.Mockito.verify") || imports.contains("org.mockito.Mockito"))
                && !packages.contains("org.mockito") && !packages.contains("org.mockito.verification")) {
            files.add(new Source("__signatures__/VerificationMode.java",
                    "package org.mockito.verification; public interface VerificationMode {}"));
            files.add(new Source("__signatures__/Mockito.java",
                    "package org.mockito; import org.mockito.verification.VerificationMode;"
                    + " public class Mockito { public static native VerificationMode times(int count);"
                    + " public static native <T> T verify(T mock);"
                    + " public static native <T> T verify(T mock, VerificationMode mode); }"));
        }
    }

    public static void main(String[] args) throws Exception {
        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        List<Source> files = new ArrayList<>();
        Map<URI,String> names = new HashMap<>();
        String profile = "";
        boolean closed = false;
        Map<String,String> properties = new HashMap<>();
        Map<String,Map<String,Set<String>>> factories = new HashMap<>();
        for (String row; (row = input.readLine()) != null;) {
            String[] fields = row.split("\t", -1);
            if (fields[0].equals("!closed")) { closed = true; continue; }
            if (fields[0].equals("!profile")) { profile = decode(fields[1]); continue; }
            if (fields[0].equals("!factory")) {
                factories.computeIfAbsent(decode(fields[1]), k -> new HashMap<>())
                        .put(decode(fields[3]), Set.of(decode(fields[4]).split(",")));
                continue;
            }
            if (fields[0].equals("!property")) {
                properties.put(decode(fields[1]), fields.length == 2 ? null : decode(fields[2]));
                continue;
            }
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
            if (classpath.isEmpty() && names.keySet().stream().noneMatch(
                    uri -> uri.getPath().startsWith("/__signatures__/")))
                addSignatures(compiler, manager, files);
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
            var units = new ArrayList<CompilationUnitTree>();
            for (var unit : task.parse())
                if (names.containsKey(unit.getSourceFile().toUri())) units.add(unit);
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
            scanner.spring.profiles = profile.isEmpty() ? Set.of() : Set.of(profile.split(","));
            scanner.spring.properties.putAll(properties);
            scanner.spring.factories.putAll(factories);
            for (File file : classpath) {
                String digest = file.getName().substring(0, 64);
                try (var jar = new java.util.zip.ZipFile(file)) {
                    jar.stream().map(entry -> entry.getName()).forEach(name -> {
                        String binary = name.substring(0, name.length() - 6).replace('/', '.');
                        scanner.libraries.put(binary, digest);
                    });
                }
            }
            if (closed) scanner.spring.model(units);
            for (var unit : units) scanner.spring.collectImports(new TreePath(unit), unit.getTypeDecls());
            for (var unit : units) scanner.collectReceivers(unit);
            scanner.spring.registerProperties();
            scanner.spring.forwardFactories();
            for (var unit : units) {
                scanner.gaps = 0;
                scanner.scan(unit, null);
                if (scanner.gaps > 0)
                    System.out.println("gaps\t"+encode(names.get(unit.getSourceFile().toUri()))+"\t"+scanner.gaps);
            }
        }
    }
}
