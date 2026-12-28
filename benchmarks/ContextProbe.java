import java.lang.reflect.Field;
import java.util.ArrayList;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.SpringBootVersion;
import org.springframework.boot.WebApplicationType;
import org.springframework.util.ClassUtils;
import org.springframework.util.ReflectionUtils;

// Observe only application beans. No input from the static graph is used.
public final class ContextProbe {
    public static void main(String[] args) throws Exception {
        if (!args[0].equals(SpringBootVersion.getVersion())) throw new IllegalStateException("Boot version");
        var app = new SpringApplication(Class.forName(args[1]));
        app.setWebApplicationType(WebApplicationType.NONE);
        try (var ctx = app.run("--spring.main.banner-mode=off", "--spring.main.log-startup-info=false",
                "--storage.location=./private-uploads", "--service.message=sample")) {
            for (int i = 2; i < args.length; i += 2) {
                String name = args[i];
                Object owner = ctx.getBean(name);
                var deps = new ArrayList<String>();
                for (String dep : ctx.getBeanFactory().getDependenciesForBean(name)) {
                    // A factory bean depends on the enclosing configuration as well as its arguments.
                    if (dep.equals(ctx.getBeanFactory().getBeanDefinition(name).getFactoryBeanName())) continue;
                    Object bean = ctx.getBean(dep);
                    Class<?> type = ClassUtils.getUserClass(bean);
                    if (!type.getName().startsWith("com.example.")) continue;
                    if (!args[i + 1].isEmpty()) {
                        Field field = ReflectionUtils.findField(owner.getClass(), args[i + 1]);
                        if (field == null) throw new IllegalStateException("Missing field");
                        field.setAccessible(true);
                        if (field.get(owner) != bean) continue;
                    }
                    deps.add(dep + "\t" + type.getName());
                }
                if (deps.size() != 1) throw new IllegalStateException("Expected one dependency for " + name);
                System.out.println("PROBE\t" + name + "\t" + deps.get(0));
            }
        }
    }
}
