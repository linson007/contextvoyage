// Read class files as data. Never add the output directory to the classpath.
// Uses the ASM classes already shipped with the standalone Kotlin compiler.
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Base64;
import org.jetbrains.org.objectweb.asm.ClassReader;
import org.jetbrains.org.objectweb.asm.ClassVisitor;
import org.jetbrains.org.objectweb.asm.Label;
import org.jetbrains.org.objectweb.asm.MethodVisitor;
import org.jetbrains.org.objectweb.asm.Opcodes;

class KotlinCalls extends ClassVisitor {
    private String owner, source;
    private boolean closed;

    KotlinCalls() {
        super(Opcodes.ASM9);
    }

    private static String encode(String s) {
        return Base64.getEncoder().encodeToString(s.getBytes(StandardCharsets.UTF_8));
    }

    private static String key(String owner, String name, String descriptor) {
        return encode(owner) + "\t" + encode(name) + "\t" + encode(descriptor);
    }

    @Override
    public void visit(int version, int access, String name, String signature, String parent, String[] interfaces) {
        owner = name;
        closed = (access & Opcodes.ACC_FINAL) != 0;
    }

    @Override
    public void visitSource(String file, String debug) {
        source = file;
    }

    @Override
    public MethodVisitor visitMethod(int access, String name, String descriptor, String signature, String[] exceptions) {
        if (source == null || name.startsWith("<") ||
                (access & (Opcodes.ACC_SYNTHETIC | Opcodes.ACC_BRIDGE | Opcodes.ACC_ABSTRACT)) != 0)
            return null;
        var method = key(owner, name, descriptor);
        boolean direct = closed || (access & (Opcodes.ACC_FINAL | Opcodes.ACC_STATIC | Opcodes.ACC_PRIVATE)) != 0;
        return new MethodVisitor(Opcodes.ASM9) {
            private int line = 0, first = 0;

            @Override
            public void visitLineNumber(int number, Label start) {
                line = number;
                if (first == 0) first = number;
            }

            @Override
            public void visitMethodInsn(int op, String type, String member, String desc, boolean isInterface) {
                if (line > 0 && !member.startsWith("<"))
                    System.out.println("C\t" + method + "\t" + line + "\t" + key(type, member, desc));
            }

            @Override
            public void visitEnd() {
                System.out.println("D\t" + method + "\t" + first + "\t" + encode(source) + "\t" + direct);
            }
        };
    }

    public static void main(String[] args) throws IOException {
        try (var entries = Files.walk(Path.of("classes"))) {
            var files = entries.filter(p -> p.toString().endsWith(".class")).sorted().iterator();
            while (files.hasNext()) {
                var reader = new ClassReader(Files.readAllBytes(files.next()));
                reader.accept(new KotlinCalls(), ClassReader.SKIP_FRAMES);
            }
        }
    }
}
