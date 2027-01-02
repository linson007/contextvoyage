# Framework dependency resolution

Choose [FastAPI](#fastapi-dependencies), [NestJS](#nestjs-providers) or [.NET registration](#net-service-registration) to trace an injected dependency. For Java, see [Spring injection](SPRING.md).

For .NET service boundaries, follow [ASP.NET routes](#aspnet-core-routes), [typed clients](#typed-httpclient-and-aspire) or [transaction saves and queued events](#transaction-saves-and-sql).

A handler with one explicit provider gives you a registration to inspect. If several providers could satisfy the same dependency, check the runtime configuration before choosing one.

When you change a provider, which handlers or classes should you review? Start at a consumer and follow the source that selects its dependency. For example, the [eShopOnWeb catalog page](https://github.com/dotnet-architecture/eShopOnWeb/blob/4da8212117e87d808d4bbc7da6286fd2147ce606/src/Web/Pages/Index.cshtml.cs#L11) asks for `ICatalogViewModelService`. Two classes implement the interface. The [registration](https://github.com/dotnet-architecture/eShopOnWeb/blob/4da8212117e87d808d4bbc7da6286fd2147ce606/src/Web/Configuration/ConfigureWebServices.cs#L17) selects the caching decorator. That decorator takes the underlying catalog service in its own constructor.

```mermaid
flowchart TD
    accTitle: How the catalog service is injected
    accDescr: IndexModel receives a cached service that wraps the catalog service. Registration lines 17 and 14 select the wrapper and register the underlying service.
    P["IndexModel"] -->|injects| D["CachedCatalogViewModelService"]
    D -->|injects| S["CatalogViewModelService"]
    R["ConfigureWebServices.cs line 17"] -.->|selects| D
    C["ConfigureWebServices.cs line 14"] -.->|registers| S
```

Solid arrows are inferred `injects` relationships. The dotted lines show the registration evidence you can inspect on those relationships. The [source checks](ACCURACY.md#framework-source-checks) include this two-step path.

## Read a result

| Framework | Consumer and provider | Where to look |
| --- | --- | --- |
| [FastAPI](#fastapi-dependencies) | Route or dependency function to a callable | `Depends` at the parameter or decorator and the callable declaration |
| [NestJS](#nestjs-providers) | A class declared in a module to its provider class | Constructor parameter, module registration and class declaration |
| [.NET](#net-service-registration) | C# constructor to a concrete service class | Parameter, service registration and class declaration |
| [Spring](SPRING.md) | Java call to a declared method with additional bean evidence | `spring_injection` on the `java_calls` site, including an explicit status and source links |

In the private dashboard, check **Overview** for injection counts. Under **Dependency graph**, inspect a node or trace a path. Expand a link to follow its provider and, where present, its registration. Review file impact before editing a shared provider. Use `index_status`, `expand_node` and `find_path` for equivalent CLI and MCP queries.

For the first three frameworks, `index_status.framework_injections` counts visible links grouped by `fastapi`, `nestjs` and `dotnet`. Each `injects` link points from the consumer to the provider. Inspect the parameter or decorator at the evidence line. Read `injection.framework`, `injection.kind`, `injection.provider` and the optional `injection.registration`. Each cited site includes a path, line and file digest. A score of 2/4 indicates an inference from source. Unsupported or ambiguous inputs can leave a gap. The counts have no denominator and do not measure resolution accuracy.

Spring keeps its existing method endpoint and possible dispatch targets. Its status counts live under `spring_injections`. The [application container study](ACCURACY.md#application-container-validation) checks all five selected FastAPI, NestJS and .NET links at runtime and compares active and absent Spring consumers across eight server configurations. The earlier [Spring guide experiment](ACCURACY.md#spring-runtime-validation) covers two smaller applications. Ordinary indexing never starts application code.

## Try all three source resolvers

Install the [language parsers](../GUIDE.md#install-it-yourself) for TypeScript and C#. Python uses its built-in AST. Run these blocks in the same shell. No Node application, Python application, .NET SDK or package restore is needed.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/src/shop"
cat > "$trial/src/shop/orders.py" <<'PY'
from typing import Annotated
from fastapi import FastAPI, Depends
app = FastAPI()

def session():
    return object()

def customer(db = Depends(session)):
    return db

@app.get("/orders")
def orders(user: Annotated[object, Depends(customer)]):
    return user
PY
cat > "$trial/src/shop/cart.ts" <<'TS'
import { Controller, Inject, Injectable, Module } from '@nestjs/common';
@Injectable() class SqlCart {}
@Controller() class Cart {
  constructor(@Inject('storage') private readonly store: SqlCart) {}
}
@Module({ controllers: [Cart], providers: [{ provide: 'storage', useClass: SqlCart }] })
export class CartModule {}
TS
cat > "$trial/src/shop/Program.cs" <<'CS'
using Microsoft.Extensions.DependencyInjection;
var services = new ServiceCollection();
services.AddScoped<IShipping, Express>();
interface IShipping {}
class Express : IShipping {}
class Checkout {
    public Checkout(IShipping shipping) {}
}
CS
contextvoyage --db "$trial/graph.sqlite" index "$trial/src"
contextvoyage --db "$trial/graph.sqlite" index_status
```

Expect two FastAPI links, one NestJS link and one .NET link. Check parse errors if a language is missing.

```sh
contextvoyage --db "$trial/graph.sqlite" find_path python:shop/orders.py.orders python:shop/orders.py.session --direction forward
contextvoyage --db "$trial/graph.sqlite" expand_node typescript:shop/cart.ts.Cart --direction forward
contextvoyage --db "$trial/graph.sqlite" expand_node csharp:shop/Program.cs.Checkout --direction forward
```

The Python path passes through `customer`. The TypeScript evidence should show `useClass` and the C# evidence should show `AddScoped`. To try an ambiguous case, add a second `AddScoped<IShipping, Express>()` call immediately after the first and repeat the index command. The C# link disappears because ContextVoyage requires a unique registration.

## FastAPI dependencies

[FastAPI dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) are callable inputs. The resolver seeds traversal from supported decorators on locally constructed `FastAPI` and `APIRouter` objects. It follows `Depends(fn)`, `Depends(dependency=fn)`, `Annotated` metadata, simple local annotated aliases, a class inferred from `Depends()` and literal decorator dependency lists. A dependency can itself request another callable. Direct local definitions and unambiguous imports inside the permission scope can supply targets.

Check manually for application overrides, router-level defaults, callable instances, re-exports, dynamically created routers and complex aliases. A declared route might never be mounted.

## NestJS providers

Use the [Nest module declaration](https://docs.nestjs.com/modules) to check which providers are visible. ContextVoyage reads literal `@Module` controllers and providers, including `useClass` mappings. It follows a class-typed constructor parameter or an explicit `@Inject` with a class or simple string token. Local registrations take priority. A directly imported module can supply an exported token. Relative named imports, including `.js` references to `.ts` sources, can connect files.

Dynamic modules, barrel exports, global visibility, symbols, property injection, `forwardRef`, `useFactory`, `useExisting` and `useValue` need manual review. Keep the registration and consumer in the same indexed scope.

## .NET service registration

The C# parser checks [service registrations](https://learn.microsoft.com/en-us/dotnet/core/extensions/dependency-injection/service-registration) in a method taking `IServiceCollection` or on a recognized top-level builder or service collection. It follows direct generic `AddScoped`, `AddTransient` and `AddSingleton` registrations using one or two named types, including self-registration. It matches visible declarations by namespace and ordinary using directives. A class with a single public constructor or primary constructor can be a consumer.

This is a syntax check. It cannot establish assignability, whether a registration method runs or the final order of all registrations. Multiple candidates, keyed services, factories, open generics, runtime scanning and complex conditional setup need manual inspection. The same syntax tree supplies class and interface regions and HTTP declarations. General C# calls and Roslyn analysis remain outside this scope.

## ASP.NET Core routes

Which service receives an order lookup? Index the parent of a caller and a controller, then trace the HTTP request. The [C# language extra](../GUIDE.md#install-it-yourself) is required. This example only parses the files.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/src/orders" "$trial/src/cart"
cat > "$trial/src/orders/Orders.cs" <<'CS'
using Microsoft.AspNetCore.Mvc;
[Route("v1/orders")]
public class OrdersController : ControllerBase {
    [HttpGet("{id:int}")]
    public int Read(int id) => id;
}
CS
cat > "$trial/src/cart/checkout.py" <<'PY'
import requests
def read():
    return requests.get("https://orders/v1/orders/31")
PY
contextvoyage --db "$trial/index.sqlite" index "$trial/src"
contextvoyage --db "$trial/index.sqlite" find_path python:cart/checkout.py.read csharp:orders/Orders.cs.OrdersController --direction forward
```

Expect `http_client` at `cart/checkout.py:3` and `http_handler` at `orders/Orders.cs:4`. Here the host matches the orders folder. Changing GET to POST or replacing 31 with a word removes the match on reindex. For a public hostname, configure service ownership explicitly. The dashboard lists the declaration in [API & events → Exposed APIs](../GUIDE.md#browse-apis-and-events) even without a matching caller.

The [route reader](../contextvoyage/aspnet.py) recognizes a subset of [MVC attribute routing](https://learn.microsoft.com/en-us/aspnet/core/mvc/controllers/routing) and [Minimal API mappings](https://learn.microsoft.com/en-us/aspnet/core/fundamentals/minimal-apis/route-handlers).

- Public controller actions and Ardalis endpoint classes can combine literal `Route` and `HttpGet`, `HttpPost`, `HttpPut`, `HttpPatch` or `HttpDelete` attributes. A leading `/` or `~/` overrides the class prefix. Standalone `[controller]` and `[action]` segments use the class name without `Controller` and the method name. Renamed and `Async`-suffixed actions need review when used as tokens.
- Direct `MapGet`, `MapPost`, `MapPut`, `MapPatch` and `MapDelete` calls can follow a top-level `WebApplication` builder, a typed endpoint parameter and literal `MapGroup` prefixes. The default [static file fallback](https://learn.microsoft.com/en-us/aspnet/core/breaking-changes/7/fallback-file-endpoints) follows ASP.NET Core 7+ GET and HEAD behavior. A catch-all cannot establish a caller link.
- A [token transformer](../contextvoyage/aspnet_conventions.py) can turn `MyAccount` into `my-account`. The resolver recognizes one top-level MVC convention registration and a single visible implementation that splits lowercase-to-uppercase ASCII boundaries with a hyphen and lowercases the result. It leaves literal segments untouched. Inspect the registration and implementation under `configuration`. An unfamiliar or competing detected transformer leaves the token route unresolved. Project expressions are never executed.

These are declarations. A static match cannot prove that the host mapped the controller or ran a registration extension. Dynamic templates, global imports, inheritance, custom conventions, URL rewriting and conditional startup can change the effective route. Check actual application settings. The [running eShopOnWeb comparison](ACCURACY.md#aspnet-route-validation) shows why checking only source citations can miss incorrect URLs.

## C sharp static calls

An overloaded caller can still supply a real call site. To keep the overloads separate, its C# node includes the one-based start line and byte column of the method declaration after `@`. These coordinates can change after an edit. Use the current citation and generation when following a path. A name-only request can return `ambiguous`. Repeat it with `file.cs:line` when the declaration occupies a distinct line.

For same-class methods, [Explore](AGENT_CONTEXT.md) supports questions such as `Who calls Basket#ApplyDiscount?`. A bare call or `this.ApplyDiscount(...)` can resolve to a unique local method with a compatible positional argument count. Expression-bodied methods and trailing default parameters are supported. These inferred links use `cs_calls`. The resolver skips competing declarations of a type in one top-level folder, shadowing of an unqualified name, ambiguous method families and virtual targets. It cannot model generated members, conditional branches or runtime overrides. Calls using a different instance and calls inside lambdas need independent verification. Nested folder grants keep only links with both declarations in the visible calling file.

With the language extra installed, `cs_calls` connects a call such as `Format.Render<Order>(order)` to a unique cross-file static method family. Open the calling file in **Dependency graph** or use `expand_node` on the caller. Check the declaring file, class, method and line. The [comparison](ACCURACY.md#cross-file-call-comparison) includes constructor callers and omitted optional arguments.

The [reader](../contextvoyage/dotnet_calls.py) looks for a simple, capitalized receiver in a method or constructor and a public or internal static method. For a static class, it checks namespace imports, visible ancestor-directory `global using` declarations, argument counts, trailing defaults and explicit generic arity. Shadowing, aliases and competing overloads can suppress the result. Directory ancestry approximates project scope. It cannot resolve project references, conditional compilation, extension methods or C# type conversions. All links are inferred within one top-level folder.

For an ordinary class such as `public class Pricing { public static int Fee(int n) => n+1; }`, the caller `Pricing.Fee(10)` must be in another file in the same directory. The resolver requires a unique visible type, one non-generic method, positional arguments and an unshadowed receiver. It skips partial types and base lists. A local variable also hides the class when a pattern binds it, as in `item is { } Pricing`, or when its spelling uses a verbatim prefix or Unicode escape. Two calls from the same method to the same target on one line produce one graph citation. A competing declaration, a matching global alias or a static import can also suppress a link. The analysis sees indexed files only. Check generated code, excluded folders and build-specific imports separately. After upgrading with the C# grammar installed, run a full refresh once to rebuild extracted facts. Keep the same index format.

Run `python3 -m benchmarks.benchmark_csharp_static` with the C# grammar, Docker and a local `mcr.microsoft.com/dotnet/sdk:8.0` image. The offline check uses Roslyn to bind 43 synthetic snippets. It compares the target file and call line without executing the sample. Three initial false positives involved deconstruction and an `out` variable. After the fix, all 20 positive and 23 negative cases agreed with Roslyn 4.11.

Repeat with `python3 -m benchmarks.benchmark_csharp_static --patterns` for 34 additional cases. The initial comparison found ten false links involving property patterns or escaped identifiers. All eight positive cases and 26 controls now agree on distinct source lines. The output retains the compiler’s raw call list, including two cases with two calls on one line. Neither set estimates application-wide recall.

For example, `namespace Shop; using Internal;` inside the same file can expose `Shop.Internal.Format`. A call inside `Reporter<T>` can now reach that helper. Inspect the source type parameters in the caller identity. A parameter called `Format` would shadow the helper. An import outside the namespace cannot introduce this relative candidate. A generic class as a caller does not establish a concrete dependency injection registration or a static helper target.

On [FluentValidation](ACCURACY.md#fluentvalidation-call-comparison), two `Configurable` overloads both accept one argument. The index leaves those calls open. Use the compiler to check argument types before selecting an implementation.

## Typed events and table mappings

With the C# language extra installed, index the parent of your checkout and inspect a publisher or a configuration class. For the [eShop replay](ACCURACY.md#eshop-event-and-table-checks), use a checkout named `eShop`.

```sh
contextvoyage --db /tmp/shop.sqlite index /path/to/checkouts
contextvoyage --db /tmp/shop.sqlite expand_node \
  'topic:dotnet:eShop:GracePeriodConfirmedIntegrationEvent' --direction both
```

The [C# extractor](../contextvoyage/dotnet_contracts.py) follows a typed `IEventBus` parameter in a primary constructor or method. A direct `PublishAsync(new PaidIntegrationEvent())` or a single local allocation in the same block can supply a candidate event. A branch, field alias or outbox record can leave a send unresolved or absent. A typed `IEventBusBuilder` or fluent `AddRabbitMqEventBus` chain can supply `AddSubscription<PaidIntegrationEvent,PaidHandler>()`. Inspect the cited lines before concluding the registration executes.

The identity `topic:dotnet:<top-level folder>:<event type>` groups candidate contracts by simple type name within one checkout. Systems using different brokers or namespaces can share that name. No cross-checkout join, queue binding, delivery guarantee or payload compatibility follows. Literal Kafka topics use separate identities.

For EF Core, a matching `IEntityTypeConfiguration<Order>` with `Configure(EntityTypeBuilder<Order> builder)` and `builder.ToTable("Orders")` keeps the existing `defines_table` mapping. A literal second schema argument produces a qualified `maps_table` link. A direct `builder.Property(x => x.Total).HasColumnName("total_amount")` on that same builder adds a property mapping. The [database view](DATABASE.md) also shows literal table and column attributes. Dynamic names and competing builders can prevent a match. A mapping alone gives no evidence of reads or writes.

## Transaction saves and SQL

To inspect an order that may be published later, start with a candidate topic in the [pinned eShop checkout](ACCURACY.md#transaction-save-checks).

```sh
contextvoyage --db /tmp/shop.sqlite expand_node \
  'topic:dotnet:eShop:OrderStartedIntegrationEvent' --direction both
```

- Follow `queues_event` to the source call. Verify `outbox_save.path`, `line` and `digest` against the second file. A typed integration service must accept the allocation through `AddAndSaveEventAsync`. The visible implementation must pass the same event and a current transaction to `IIntegrationEventLogService.SaveEventAsync`. The private dashboard shows the transaction citation. Check the actual service registration, database commit, relay and broker separately.
- A simple `if/else` that assigns two different allocations to one local before `PublishAsync` produces two `may_publish` candidates. The publication stays unresolved. Do not count two sends or assume a particular branch ran.
- A constant `CommandText` on a recognized local ADO.NET command followed by `ExecuteReader`, `ExecuteNonQuery`, `ExecuteScalar` or their async variants can produce `reads_table` and `writes_table`. The extractor checks the block, SQL literal and table scope. An EF mapping, a dynamic query or an unexecuted declaration alone supplies no operation. Wrappers and aliases can hide mutations. No database connection is opened.

Refresh the full source index after upgrading and use matching settings for both revisions. Nested grants omit derived static calls and transaction links because the source call and supporting file can have different permissions.

## Typed HttpClient and Aspire

A C# [typed HTTP client](../contextvoyage/dotnet_http.py) can supply a destination in one file while calling a relative URL in another. For example, a POST to `/api/webhooks` can resolve through `AddHttpClient<WebhooksClient>` and the Aspire resource `webhooks-api`. Follow `http_client` and `http_handler` and inspect the `configuration` array on each edge. In the [eShop study](ACCURACY.md#typed-http-client-checks) the global import, client setup and project declaration each supplied a different citation.

- Look for `HttpClient` on the class primary constructor. The reader recognizes direct calls such as `GetFromJsonAsync` and `PostAsJsonAsync`, and a local `HttpRequestMessage` with a fixed verb passed to `SendAsync`. A supported literal absolute HTTP URL can use the regular service matcher. It excludes credentials, query strings and fragments.
- Relative paths must be literals or simple constant or readonly fields. The reader requires a unique compatible typed registration and a direct `BaseAddress` assignment in its callback. It accepts simple HTTP, HTTPS or `https+http` host origins. It follows explicit namespace imports or an applicable `global using` shared by the registration and consumer.
- A direct `DistributedApplication.CreateBuilder` and `AddDotnetProject` call must identify one provider folder inside the same top-level checkout. No project file, DNS lookup or SDK build is needed. A conflicting service declaration or ambiguous resource blocks the join. Keep client, startup and provider sources in scope.
- For these calls, matching considers the HTTP method and case-insensitive ASP.NET literals. A numeric `HasApiVersion` decoration can preserve a group prefix. The index cannot establish version compatibility. Competing equally specific handlers stay unresolved.

Review runtime overrides, factories, request mutations, dynamic base URLs, API version negotiation and custom message handlers manually. A source-level connection does not establish traffic or authorize an operation.

## How the index rebuilds framework links

- **Injection.** The [resolver](../contextvoyage/injection.py) reads per-file declarations from `bindings`. When a staged refresh adds or removes an input, the writer rebuilds affected `injects` relationships in the same transaction. Private replica publication repeats the resolution. Impact queries can follow changes back to consumers.
- **C# calls and events.** The [C# resolver](../contextvoyage/dotnet_calls.py) rebuilds `cs_calls` and `queues_event` from declarations and call records. Removing the save operation can invalidate a queue link even if the caller has not changed. [Payload comparisons](ACCURACY.md#cross-language-event-contracts) cite visible consumer reads.
- **HTTP.** The [HTTP resolver](../contextvoyage/http_links.py) combines route conventions and handler templates before matching clients to services. A change to startup configuration can redirect a client or make its destination ambiguous. Configuration citations on both sides let the query check folder permissions. Replicas can rebuild these HTTP links from the published facts without retaining source text.

## Refresh and permissions

Choose the parent of each checkout as the workspace root. Files in a top-level directory form one resolution scope. Files at the root form a separate scope. Keep unrelated applications in separate folders. A shared source tree can contain more than one application context. The [extractors](../contextvoyage/injection.py) and [C# parser](../contextvoyage/dotnet.py) record file-local facts. After a change, the resolver rebuilds links using the current snapshot. Removing a provider or changing a registration can invalidate a link in an unchanged file.

Upgrade the language extra and run a full `contextvoyage refresh` on each managed workspace. Rebuild comparison indexes with matching settings. Republish private replicas and restart readers. The saved index format and gateway permissions are unchanged. Nested folder grants suppress inferred injection links and counts because an unseen module may affect the choice. Source-free hub bundles omit these bindings. With `--code`, private indexes can now retain C# source. Review [retention and access](../SECURITY.md) before sharing.
