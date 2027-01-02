# Spring dependency injection

| What you know | Model to use | What to verify |
| --- | --- | --- |
| Only source and selected settings | [Default](#select-runtime-conditions) | Unresolved conditions and missing providers |
| All relevant beans and switches are present | [Closed world](#spring-closed-world) | Completeness of the compilation unit |
| You have a registration snapshot | [Factory inventory](#spring-factory-inventory) | Matching revision and runtime settings |

In the [payment example](#try-a-payment-service), enabling the cards switch selects the qualified provider. Omit the switch and the result stays conditional. Disabling it leaves the qualified bean missing. A primary cash provider cannot satisfy the card qualifier.

[Ordered profiles](#ordered-profiles) require v1.1.62 or later. Changing their order can change the selected configuration.

When a service calls `payment.pay()`, javac can identify the `Payment.pay` declaration. To find the code that may actually run, check how the application obtains `payment`. ContextVoyage uses the visible Spring declarations and any configuration you supply to suggest a bean. You can inspect the injection point and the provider before following a proposed implementation.

For XML jobs, Java `JobBuilder` and `StepBuilder` chains, launchers and file transfers, use the [batch workflow catalog](BATCHES.md). Its syntax and configuration analysis runs without javac. Inspect the selected profile and verify runtime bean selection independently.

## Try a payment service

Use JDK 17+ and the [language parsers](COMPILER.md#java-method-resolution). This shell example builds a disposable source tree and a private settings file. The example needs no Spring dependencies or application startup.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/shop/src/main/java"
cat > "$trial/shop/src/main/java/Checkout.java" <<'JAVA'
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.*;
import org.springframework.stereotype.Service;

interface Payment { void pay(); }
class Card implements Payment { public void pay() {} }
@Service @Primary class Cash implements Payment { public void pay() {} }

@Configuration
class Payments {
    @Bean("online") @Profile("qa")
    @ConditionalOnProperty(prefix="checkout", name="cards", havingValue="true")
    Payment card() { return new Card(); }
}

@Service
class Checkout {
    private final Payment payment;
    Checkout(@Qualifier("online") Payment selected) { this.payment = selected; }
    void submit() { payment.pay(); }
}
JAVA
printf '%s\n' '{"checkout.cards":true}' > "$trial/switches.json"
contextvoyage --db "$trial/qa.sqlite" index "$trial/shop" --java-modules \
  --spring-profile qa --spring-properties "$trial/switches.json"
contextvoyage --db "$trial/qa.sqlite" index_status
contextvoyage --db "$trial/qa.sqlite" expand_node \
  'java:src/main/java/Checkout.java.Checkout.submit' --direction forward
```

Look for `spring_injection.bean` equal to `online`, `reason` equal to `qualifier` and `origin` equal to `factory`. The qualifier narrows the set before `@Primary` can select Cash. The method body suggested by `receiver_candidates` is `Card.pay`. The complete `dispatch_candidates` list still contains `Cash.pay`.

To see why a deployment setting matters, repeat the index with the flag disabled.

```sh
printf '%s\n' '{"checkout.cards":false}' > "$trial/switches.json"
contextvoyage --db "$trial/qa.sqlite" index "$trial/shop" --java-modules \
  --spring-profile qa --spring-properties "$trial/switches.json"
contextvoyage --db "$trial/qa.sqlite" find_path \
  'java:src/main/java/Checkout.java.Checkout.submit' \
  'java:src/main/java/Checkout.java.Payment.pay' --direction forward
```

The static call is still there. The qualified bean is now `missing` in this configuration. Omitting the property file leaves the condition undecided and returns `conditional`. Neither case should direct a reviewer to Cash. To investigate a production issue, confirm the effective application settings and consult runtime evidence.

## How resolution works

```mermaid
flowchart TD
    accTitle: How Spring selects a provider
    accDescr: The compiler identifies a receiver and its injection point. Conditions and qualifiers narrow matching beans. One choice or one primary yields a citation. Missing configuration, missing beans and ambiguity are reported separately.
    A["Java call to a source declaration"] --> B["Identify the receiver by compiler symbol"]
    B --> C["Find its injection point"]
    C --> D["Match visible beans by assignable type"]
    D --> E["Apply active conditions and the qualifier"]
    E --> F{"One known choice?"}
    F -->|Yes| H["Cite injection and provider"]
    F -->|Several| G{"One primary?"}
    G -->|Yes| H
    G -->|No| J["Report ambiguity"]
    E -->|Unknown condition| K["Ask for configuration"]
    E -->|No matches| L["Report a missing candidate"]
    H --> I["Suggest a visible body when known"]
```

The [Java helper](../contextvoyage/compiler/AnalyzeJava.java) collects declarations before visiting calls. It uses javac symbols within the current compiler unit, including the sources visible under an approved [module plan](COMPILER.md#plan-java-dependencies). A compiler unit approximates an application context. Grouping two separate applications can introduce competing candidates. Separating a consumer from its configuration can hide a provider.

1. Identify a concrete class marked `@Component`, `@Service`, `@Repository`, `@Controller`, `@RestController`, `@Configuration` or `@SpringBootApplication`. Read literal names, qualifiers and `@Primary`. Explicitly imported or fully qualified annotations work even when the Spring libraries are absent.
2. Register `@Bean` methods on those classes by declared return type. The method name is the default bean name. Literal `name` or `value` aliases are supported. A body containing just `return new Type(...);` can supply a concrete type. A branch, proxy or delegated construction leaves the implementation open. A method with `autowireCandidate=false` is excluded.
3. Recognize `@Autowired` or Javax/Jakarta `@Inject` fields and method parameters, a single constructor or an explicitly injected constructor, and `@Bean` parameters. A single direct assignment from a constructor or injected method parameter can establish a field. Reassignment suppresses the hint. For a plain object returned directly by a factory, ContextVoyage can follow an unchanged parameter through the constructor selected by javac to a field of the same type. It requires a single allocation, an unambiguous registration and a straight-line assignment. The factory parameter supplies the qualifier and the citation. Multiple calls to the same target from the same caller on one line cannot be separated reliably.
4. For each eligible call through the injected variable, check compatible declared types. A literal `@Qualifier` or `@Named` narrows candidates by qualifier or, in its absence, bean name or alias. A unique primary can break a remaining tie. The analyzer excludes the [consumer itself](https://docs.spring.io/spring-framework/reference/core/beans/annotation-config/autowired.html) from ordinary candidates, including a primary decorator. It leaves fallback self-injection unresolved. A known unique primary can win over a conditional non-primary. A competing conditional primary keeps the decision open.
5. Store the decision as evidence on the existing `java_calls` site. Suggest an implementation only when javac also finds it in the visible hierarchy. The static edge, shortest paths, impact propagation and [confidence scores](CONTEXT.md#relationship-confidence) stay unchanged.

Spring’s references explain [autowiring](https://docs.spring.io/spring-framework/reference/core/beans/annotation-config/autowired.html), [qualifier narrowing](https://docs.spring.io/spring-framework/reference/core/beans/annotation-config/autowired-qualifiers.html), [primary beans](https://docs.spring.io/spring-framework/reference/core/beans/annotation-config/autowired-primary.html) and [factory methods](https://docs.spring.io/spring-framework/reference/core/beans/java/bean-annotation.html). ContextVoyage implements the source patterns described above.

## Configuration properties

A component can explicitly register a [Spring Boot configuration properties class](https://docs.spring.io/spring-boot/reference/features/external-config.html) with `@EnableConfigurationProperties(Settings.class)`. If `demo.Settings` has `@ConfigurationProperties("orders")`, look for the bean `orders-demo.Settings` and `origin` equal to `properties`. Without a prefix, the full class name is used. ContextVoyage reads the class literal and declaration. Property values and deployment secrets are unnecessary.

A properties declaration alone does not establish registration. Automatic property scanning, external configuration imports and generated sources can leave gaps. Calls made in constructor bodies can now appear under `<init>`, with signatures for overloaded constructors. The [runtime validation](ACCURACY.md#spring-runtime-validation) shows how two real application contexts exposed these cases. For other frameworks, see [FastAPI, NestJS and .NET](INJECTION.md).

## Select runtime conditions

Use the same options on each standalone `index` or `contextvoyage-sync` run. Keep separate indexes for different deployments. Profile and property inputs apply to the whole index. The indexer never starts a Spring container, executes factory methods or reads process environment variables to decide a bean.

| Input | What ContextVoyage uses |
| --- | --- |
| `--spring-profile qa` | One or more comma-separated names for Spring [profiles](https://docs.spring.io/spring-framework/reference/core/beans/environment.html). Literal names, `!name` and arrays of alternatives work on a component or factory. No selection leaves profile-dependent choices open. This option also affects [Spring configuration links](CONTEXT.md). |
| `--spring-properties FILE` | An operator-provided JSON object for [ConditionalOnProperty](https://docs.spring.io/spring-boot/api/java/org/springframework/boot/autoconfigure/condition/ConditionalOnProperty.html). Java compiler analysis is required. Use exact keys, including any prefix. All listed annotation names must match. |
| Boolean or simple string | Compare to `havingValue` without case sensitivity. With no expected value, any supplied value other than `false` matches. |
| Explicit JSON `null` | Model a known absent property. Use the annotation's `matchIfMissing` setting, which defaults to false. |
| Omitted key | Unknown by default, even with `matchIfMissing`. The optional closed-world model treats an omitted switch as absent. |

Keep the JSON file outside indexed source. Use only nonsecret switches. The file may contain 1–256 keys and at most 64 KiB. Keys and string values accept 1–160 letters, digits, underscores, dots or hyphens. Duplicate keys, links in place of the file and nested objects are rejected. Property selections pass through the helper's standard input. The index records a fingerprint for refresh and the resulting decision. A decision can reveal the state of a switch.

The planner does not derive effective property values from YAML, properties files, environment overrides, remote configuration or a running container. The other [Spring configuration extractors](../GUIDE.md#choose-what-to-index) retain their existing behavior.

## Spring closed world

Use `--spring-closed-world` only when the Java compiler unit contains the relevant providers and you know all the effective property switches. For example, run the [payment example](#try-a-payment-service) again with a separate database.

```sh
contextvoyage --db "$trial/model.sqlite" index "$trial/shop" --java-modules \
  --spring-profile qa --spring-properties "$trial/switches.json" --spring-closed-world
contextvoyage --db "$trial/model.sqlite" expand_node \
  'java:src/main/java/Checkout.java.Checkout.submit' --direction forward
```

Look for `closed_world: true` under `spring_injection` or **closed-world model** in the private dashboard. This identifies a source assumption. Use a fresh database per profile, pass the same flags on each standalone sync and choose either `--java` or `--java-modules`. The option cannot be combined with `--spring-factories`.

- An omitted property now means absent. `matchIfMissing` applies. With no explicit profile, profile-dependent choices can still be unknown.
- `@ConditionalOnBean` and `@ConditionalOnMissingBean` check one assignable declared type or a factory's implicit return type. Visible but uncertain providers block proof of absence. The model accounts for literal `@Import` sibling order and earlier nested imports. After eight passes, unsettled bean conditions stay unknown.
- `@ConditionalOnClass` can use a class visible to javac or an explicitly identified superclass or interface required by a concrete source class. A plain import alone cannot establish availability.
- For `@Conditional` the model recognizes a source subclass of `AllNestedConditions` with a simple `REGISTER_BEAN` constructor and static nested property conditions. Prefer explicit imports for these types. Arbitrary predicates, unsupported selectors and unresolved class references can leave the decision open.

External beans, component scans, test sources, missing classpath entries, configuration order and parent application contexts can invalidate the assumption. Keep the default when these inputs are unknown. The [closed-world replay](ACCURACY.md#spring-closed-world-replay) uses runtime observations only to score predictions.

## Ordered profiles

Use the same ordered names for standalone indexing and synchronization. For example, to analyze a Git checkout with a JDK and the Java language extra, run

```sh
contextvoyage --db qa-east.sqlite index "$CHECKOUT" --git --java-modules --spring-profile qa,east
```

Both `@Profile("qa")` and `@Profile("east")` can enable beans. A bean marked `@Profile("!qa")` is excluded. Two enabled implementations can leave a call ambiguous. Explicitly list distinct names without spaces. The factory inventory's `profile` field must match the complete ordered string.

Within a directory, supported keys from `application-east.yml` override `application-qa.properties` when east comes last. Within one profile, properties take precedence over YAML. In a single YAML file, later matching documents win in file order. Conflicting shared Config Server prefixes remain ambiguous. Java annotations and YAML support grouped expressions such as `(qa | staging) & !(west | test)`. Use one operator per level. The parser caps expressions at 512 characters and 12 recursive steps. Invalid forms leave Java conditions uncertain and skip YAML matches. Verify runtime overrides separately. Simple same-file URL references and nested remote URL defaults such as `${HOST:${service.url:https://orders}}` expand within 32 substitutions and a 4,096-character limit. This does not model all Spring property sources.

### Import a pinned properties file

For an indexed `src/main/resources/application.properties` containing exactly one `spring.config.import=routes.properties`, use the following options on both the indexer and Git poller.

```sh
contextvoyage --db qa-east.sqlite index "$CHECKOUT" --git --spring-profile qa,east \
  --spring-import src/main/resources/routes.properties
```

The same command accepts `spring.config.import=optional:routes.properties` when the approved file exists. ContextVoyage requires every explicitly selected input even if Spring could start without it. Remove the flag when the file is absent.

Supply the workspace-relative path, including the checkout name in a multi-repository root. Use a dedicated, reviewed, nonsecret file. Approve one otherwise unindexed sibling per directory, up to 64 paths. Both files must be regular Git blobs of at most 256 KiB. The importer reads the pinned tree and stores the imported digest and selected settings with omitted excerpts. The imported body stays out of search. Changed keys override base settings and are overridden by profile files. Removing the declaration or file while keeping the flag fails the refresh. Remove the flag to stop importing. Nested imports, remote servers, directory traversal, symlinks and conditional import documents are unsupported. Use simple single-line key=value entries.

Refresh existing indexes once to pick up the new extractor. To activate or reorder profiles, refresh with all original options and the new list, regenerate any inventory and compiler imports, republish shared snapshots and restart readers. Separate deployment configurations need separate indexes. Managed refreshes do not supply these inputs.

## Spring factory inventory

When a profile and switches leave a call conditional, a trusted operator can supply the factory methods registered in that application context. Use `--spring-factories FILE` on a standalone Java `index` or `contextvoyage-sync`. This is optional. An ordinary index never contacts the application.

The [Spring probe](../benchmarks/containers/ServerProbe.java) reads `AnnotatedBeanDefinition.getFactoryMethodMetadata()` for every registered factory. Export the declaring class and method name before inspecting consumers. For each included class, supply the complete set of active factory methods for that deployment. A partial list can hide a conditional sibling. Omit a class if you cannot establish the full list. Never include customer data, bean instances, environment dumps or consumer-to-provider links.

To try the format on the [payment example](#try-a-payment-service), assume the QA registry lists `Payments.card`. Use the same shell session. This example simulates a registry export.

```sh
printf '%s\n' '{"checkout.cards":true}' > "$trial/switches.json"
python3 - "$trial" <<'PY'
import hashlib, json, sys
from pathlib import Path
trial = Path(sys.argv[1])
path = "src/main/java/Checkout.java"
def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()
inventory = {
    "profile": "qa",
    "properties_sha256": digest(trial / "switches.json"),
    "files": {path: {
        "sha256": digest(trial / "shop" / path),
        "classes": {"Payments": ["card"]}
    }}
}
(trial / "factories.json").write_text(json.dumps(inventory))
PY
contextvoyage --db "$trial/qa.sqlite" index "$trial/shop" --java-modules \
  --spring-profile qa --spring-properties "$trial/switches.json" \
  --spring-factories "$trial/factories.json"
contextvoyage --db "$trial/qa.sqlite" expand_node \
  'java:src/main/java/Checkout.java.Checkout.submit' --direction forward
```

Keep this private JSON file outside the indexed workspace. Use workspace-relative Java paths and binary class names such as `demo.Setup$Payments`. Supply `""` for an unspecified profile and the SHA-256 of empty bytes when omitting the properties file. Digests cover exact bytes, including trailing newlines. The file limit is 1 MiB, with up to 1,024 paths, 256 classes per path and 256 distinct method names per class. Changed or missing indexed files, a profile mismatch or a changed properties file invalidate the refresh. The digests check consistency. They cannot authenticate an export or detect unrelated changes in a deployed context.

Only conditional `@Bean` methods on a listed configuration class can be enabled or excluded by the list. An explicit negative profile or property condition still wins. An unknown or overloaded entry leaves that class to source analysis. Omitted classes retain source behavior. An inventory cannot create a source declaration or resolve a dynamic method body.

Look for `factory_inventory: true` on Spring evidence in the assisted compiler unit and **factory inventory** beside the injection in the dashboard. The label applies even when source evidence alone would have made the same choice. Reindex without the file to remove the assistance. Refresh the export when the deployment changes. Compare the [paired container results](ACCURACY.md#spring-factory-inventory-replay).

## Read the evidence

On a managed workspace, enable `contextvoyage refresh --java-modules`. **Overview** shows the count of call sites with a matched bean when injection evidence is available. Under **Dependency graph**, inspect a Java node or trace a path and open the call details. Follow the injection and provider links to check the cited declarations. Managed refreshes use source evidence alone. Use the standalone commands above for profiles, property switches or a factory inventory.

CLI and MCP clients can use `index_status.spring_injections` for visible site counts and `expand_node` or `find_path` for `evidence[].spring_injection`. Counts refer to annotated call sites with a local compiler target. A bean referenced at five different sites can contribute five matches. A missing summary means no such evidence was returned.

| Status | How to read it |
| --- | --- |
| `matched` | Inspect `bean`, `reason`, `origin`, `implementation` and the `injection` and `provider` citations. Each citation contains a path, line and digest. A `dynamic` factory still needs runtime verification. |
| `ambiguous` | Several candidates remain and there is no unique primary. Check the configuration and any custom qualifiers. |
| `conditional` | The decision depends on missing settings or an unsupported condition. Check the active deployment. |
| `missing` | The visible inputs have no eligible match. Review source groups, profile, generated classes and imported configuration. |

Check `kind` for `field`, `constructor`, `method` or `factory` injection. The selection reason is `single`, `qualifier`, `primary` or `qualifier_primary`. A suggested body has the value `spring` in `receiver_candidates`. The value describes the basis for a suggestion. It cannot establish execution.

When checking a factory against a running context, compare the declaring class and method as well as the bean name. The [container study](ACCURACY.md#spring-profiles-and-feature-switches) found two different configurations declaring the same repository bean. The runtime check identified which factory was active in each profile.

## Composed property conditions

Some applications put a switch on a marker annotation, then use that marker on a configuration class. For example, Data Flow's [task marker](https://github.com/spring-cloud/spring-cloud-dataflow/blob/aded769567a338ee32c1606ab78ec848e89d3b4e/spring-cloud-dataflow-server-core/src/main/java/org/springframework/cloud/dataflow/server/config/features/ConditionalOnTasksEnabled.java) uses constants for the property prefix and name. The [task configuration](https://github.com/spring-cloud/spring-cloud-dataflow/blob/aded769567a338ee32c1606ab78ec848e89d3b4e/spring-cloud-dataflow-server-core/src/main/java/org/springframework/cloud/dataflow/server/config/features/TaskConfiguration.java) also imports the configuration that declares the delete service.

For markers named `Conditional…`, the Java helper follows one source declaration with runtime retention, no members and a single `@ConditionalOnProperty`. It accepts literals and source-visible `static final` string or boolean constants that javac can evaluate. Custom alias attributes, extra conditions and unavailable marker declarations keep the choice open.

A direct `@Import` with a class literal records which configuration supplies the import. If all visible imports of a provider configuration are off or unresolved, its factories remain conditional. An independent component scan could still register the configuration. A separate active import can supply it. Merely nesting one class inside another does not establish how Spring registered it. This check covers direct imports only. Review selectors, registrars and transitive import chains manually.

The [container validation](ACCURACY.md#application-container-validation) includes both task states. With tasks enabled, inspect `saveTaskService` and `deleteTaskService`. With tasks disabled, the first has no matching provider and the second remains conditional. Ordinary Java calls remain visible in both indexes.

## How the index stores Spring decisions

The [Java helper](../contextvoyage/compiler/AnalyzeJava.java) reports the selected provider alongside the declared call target. The [compiler adapter](../contextvoyage/java_analysis.py) checks the source paths and withholds the decision if multiple calls would share one stored location. The writer keys the evidence in `bindings` by caller, declaration and line. The `java_calls` relationship still points to the declared method.

A change to the Java compiler version, selected properties or closed-world mode invalidates the compiler facts. Queries check visible file digests before attaching injection and provider locations. The [runtime validation experiment](ACCURACY.md#spring-runtime-validation) runs separately from indexing, the dashboard and the gateway.

## Limits and rollout

This analysis covers single-valued local Java calls. Component scans, other composed annotations, inherited injection, parameter-name fallback, collections, lazy providers, XML bean definitions, proxies, generated constructors, complex profile expressions and arbitrary conditions can change the runtime answer. Missing dependencies, compiler failures and truncation can also hide evidence. Review the [three-project validation](ACCURACY.md#spring-injection-validation) before extrapolating.

Upgrade and run a full refresh with Java analysis enabled. Rebuild both sides of comparisons with matching settings, republish private replicas and restart readers. The existing index format and permission model still apply. Nested folder grants omit Spring decisions and receiver suggestions because another file may supply the selection evidence. Source-free hub exports omit these bindings. Review [security guidance](../SECURITY.md) before sharing a private index.
