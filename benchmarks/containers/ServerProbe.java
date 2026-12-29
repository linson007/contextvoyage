import java.util.Arrays;
import org.springframework.beans.factory.support.RootBeanDefinition;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.SpringBootVersion;
import org.springframework.util.ClassUtils;
import org.springframework.util.ReflectionUtils;

// Only consumer identifiers and field names enter the probe. Spring supplies the dependencies.
public final class ServerProbe {
    public static void main(String[] args) throws Exception {
        var app = new SpringApplication(Class.forName(args[0]));
        try (var ctx = app.run(Arrays.copyOfRange(args, 2, args.length))) {
            var factory = ctx.getBeanFactory();
            System.out.println("BOOT\t" + SpringBootVersion.getVersion() + "\t" +
                    String.join(",", ctx.getEnvironment().getActiveProfiles()));
            for (String site : args[1].split(",")) {
                String[] parts = site.split(":");
                String owner = parts[0];
                if (!ctx.containsBean(owner)) {
                    System.out.println("ABSENT\t" + site);
                    continue;
                }
                Object bean = ctx.getBean(owner);
                System.out.println("PRESENT\t" + site + "\t" + ClassUtils.getUserClass(bean).getName());
                if (parts.length == 1) continue;
                Object injection = null;
                if (!parts[1].equals("factory")) {
                    var field = ReflectionUtils.findField(bean.getClass(), parts[1]);
                    if (field == null) throw new IllegalStateException("No such field: " + site);
                    ReflectionUtils.makeAccessible(field);
                    injection = field.get(bean);
                    if (injection == null) throw new IllegalStateException("Null field: " + site);
                }
                String holder = factory.getBeanDefinition(owner).getFactoryBeanName();
                int count = 0;
                for (String dependency : factory.getDependenciesForBean(owner)) {
                    if (dependency.equals(holder)) continue;
                    Object candidate = ctx.getBean(dependency);
                    if (injection != null && candidate != injection) continue;
                    String type = ClassUtils.getUserClass(candidate).getName();
                    if (injection == null && !type.endsWith("RepositoryFactory")) continue;
                    var definition = (RootBeanDefinition) factory.getMergedBeanDefinition(dependency);
                    var method = definition.getResolvedFactoryMethod();
                    if (method == null) throw new IllegalStateException("No factory method for " + site);
                    System.out.println("DV\t" + site + "\t" + dependency + "\t" + type + "\t" +
                            method.getDeclaringClass().getName() + "\t" + method.getName());
                    count++;
                }
                if (count != 1) throw new IllegalStateException("Expected one dependency for " + site);
            }
        }
    }
}
