"""Controller and Minimal API evidence and cross-workspace controls."""

import json
import unittest
from pathlib import Path

from benchmarks import benchmark_aspnet
from contextvoyage import engine, graph, impact
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

HOST = """var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();
"""

MVC = """using Microsoft.AspNetCore.Mvc;
namespace Shop.Api;
[ApiController]
[Route("api/items")]
public class ItemsController : ControllerBase {
    [HttpGet("{id:int}")]
    public string Show(int id) => "ok";
    [HttpPost, Route("new")]
    public void Create() {}
    [HttpGet("~/health")]
    public string Health() => "ok";
    [HttpDelete]
    [NonAction]
    public void Private() {}
    [HttpPatch("not-public")]
    private void Patch() {}
}
"""


SETUP = """using Microsoft.AspNetCore.Mvc.ApplicationModels;
using Demo;
var builder = WebApplication.CreateBuilder(args);
builder.Services.AddControllers(options => {
    options.Conventions.Add(new RouteTokenTransformerConvention(new FormatNames()));
});
var app = builder.Build();
app.MapControllers();
"""

TRANSFORM = """using Microsoft.AspNetCore.Routing;
using System.Text.RegularExpressions;
namespace Demo;
public class FormatNames : IOutboundParameterTransformer {
    public string TransformOutbound(object input) =>
        Regex.Replace(input.ToString(), "([a-z])([A-Z])", "$1-$2").ToLowerInvariant();
}
"""

TOKEN = """using Microsoft.AspNetCore.Mvc;
[Route("v1/[controller]/[action]")]
public class CustomerOrderController : ControllerBase {
    [HttpGet("byId/{id}")] public void ViewCart() {}
}
"""

CALLER = 'def read(): return requests.get("https://orders/v1/customer-order/view-cart/byId/10")'


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar")
class AspNet(Workspace):
    def routes(self, db):
        return db.execute(
            "SELECT dst,line FROM edges WHERE rel='handles' AND dst LIKE 'route:%' ORDER BY path,line,dst"
        ).fetchall()

    def test_transformer_proof_scope_and_invalidation(self):
        config = self.write("orders/Program.cs", SETUP)
        transformer = self.write("orders/Rules/FormatNames.cs", TRANSFORM)
        self.write("orders/Controllers/Orders.cs", TOKEN)
        self.write("cart/client.py", CALLER)
        self.write("other/Rules.cs", TRANSFORM)
        db = self.index()

        def evidence():
            return [
                graph.fact(db, row, {})
                for row in db.execute(
                    """SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                WHERE rel in ('http_client','http_handler','handles') AND dst NOT GLOB 'unresolved:*'"""
                )
            ]

        self.assertEqual(self.routes(db), [("route:GET /v1/customer-order/view-cart/byId/{id}", 4)])
        self.assertEqual(len(evidence()), 3)
        targets = impact.path_nodes(db, ["orders/Rules/FormatNames.cs"])
        self.assertIn("route:GET /v1/customer-order/view-cart/byId/{id}", targets)
        self.assertIn("service-http:GET orders/v1/customer-order/view-cart/byId/10", targets)
        for row in evidence():
            self.assertEqual(
                [(p["path"], p["line"]) for p in row["configuration"]],
                [("orders/Program.cs", 5), ("orders/Rules/FormatNames.cs", 5)],
            )
        restricted = self.index()
        graph.restrict(restricted, ["orders/Controllers", "cart"])
        self.assertEqual(
            restricted.execute(
                "SELECT count(*) FROM edges WHERE rel IN ('http_client','http_handler','handles')"
            ).fetchone()[0],
            0,
        )
        for source in (
            TRANSFORM.replace("$1-$2", "$1 $2"),
            TRANSFORM.replace("namespace Demo", "namespace Other"),
            "",
        ):
            transformer.write_text(source)
            engine.index(db, self.root, code=True)
            self.assertFalse(evidence())
            self.assertFalse(self.routes(db))
        transformer.write_text(TRANSFORM)
        engine.index(db, self.root, code=True)
        self.assertEqual(len(evidence()), 3)
        config.write_text(SETUP.replace("builder.Services.", "if (flag) builder.Services."))
        engine.index(db, self.root, code=True)
        self.assertFalse(evidence())
        for source in (
            SETUP.replace("builder.Services", "foreign.Services"),
            SETUP + SETUP[SETUP.index("builder.Services") :],
        ):
            config.write_text(source)
            engine.index(db, self.root, code=True)
            self.assertFalse(evidence())
        config.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(self.routes(db), [("route:GET /v1/CustomerOrder/ViewCart/byId/{id}", 4)])
        self.assertEqual(self.routes(db), self.routes(self.index()))

    def test_static_fallback_is_never_a_caller_destination(self):
        self.write(
            "orders/Program.cs",
            HOST
            + """
app.MapFallbackToFile("index.html");
app.MapFallbackToFile("custom", "other.html");
app.MapFallbackToFile("override.html").WithMetadata(custom);
""",
        )
        self.write("cart/client.py", 'def fetch(): return requests.get("https://orders/unknown")')
        db = self.index()
        self.assertEqual(
            self.routes(db), [("route:GET /{*path:nonfile}", 4), ("route:HEAD /{*path:nonfile}", 4)]
        )
        self.assertFalse(db.execute("SELECT dst FROM edges WHERE rel='http_handler'").fetchall())

    def test_attribute_routes_and_unrelated_names(self):
        self.write("shop/Items.cs", MVC)
        self.write("other/Foreign.cs", MVC.replace("Microsoft.AspNetCore.Mvc", "Example.Mvc"))
        self.write(
            "shop/Mixed.cs",
            """using Microsoft.AspNetCore.Mvc;
public class Unrelated {
    [HttpPost("no")] public void Ignored() {}
}
[Route("app")]
public class UnknownController : ControllerBase {
    [HttpGet(Names.Dynamic)] public void A() {}
    [Route(Unknown), HttpGet] public void B() {}
    [HttpGet("[area]")] public void C() {}
    [HttpPost("orders" + Id)] public void D() {}
}
""",
        )
        db = self.index()
        self.assertEqual(
            self.routes(db),
            [
                ("route:GET /api/items/{id:int}", 6),
                ("route:POST /api/items/new", 8),
                ("route:GET /health", 10),
            ],
        )

    def test_controller_and_action_tokens_require_supported_defaults(self):
        self.write(
            "api/Product.cs",
            """using Microsoft.AspNetCore.Mvc;
[Route("api/[controller]/[action]")]
public class StockController : ControllerBase {
    [HttpGet("{id}")] public void Details() {}
    [HttpPost, ActionName("new")] public void Create() {}
    [HttpGet] public void ReadAsync() {}
    [HttpGet] public void Generic<T>() {}
    [HttpGet("/status")] public void CheckAsync() {}
    [HttpGet("[area]")] public void Unsupported() {}
}
[Route("x"), NonController]
public class OtherController { [HttpGet] public void Nope() {} }
""",
        )
        self.assertEqual(
            self.routes(self.index()), [("route:GET /api/Stock/Details/{id}", 4), ("route:GET /status", 8)]
        )

    def test_inline_group_and_shadowed_parameter(self):
        self.write(
            "shop/Program.cs",
            HOST
            + """
app.MapGroup("/api").MapGroup("/orders").MapGet("{id}", Show);
app.MapGroup(Dynamic()).MapGet("/no", Show);
app.MapGroup("/x").Unknown().MapGet("/no", Show);
app.MapGet("/[controller]", Show);
app.MapGet("/x/{id?}", Show);
app.MapGet("/x/{*path}", Show);
app.MapGet("/x/" + tenant, Show);
app.MapGet("/x/{id:int:min(5)}", Show);
""",
        )
        self.write(
            "shop/Handlers.cs",
            """using Microsoft.AspNetCore.Routing;
class Register {
    void Setup(IEndpointRouteBuilder builder) {
        builder = GetOther();
        builder.MapGet("/other", Show);
    }
}
""",
        )
        self.assertEqual(self.routes(self.index()), [("route:GET /api/orders/{id}", 4)])

    def test_minimal_routes_and_groups(self):
        self.write(
            "shop/Program.cs",
            HOST
            + """var orders = app.MapGroup("/v1");
var lines = orders.MapGroup("/orders");
lines.MapPut("/{id}", Update).WithName("Update");
app.MapPost("reindex", () => Results.Ok());
var unknown = orders.MapGroup(ReadPrefix());
unknown.MapGet("/skipped", Get);
other.MapGet("/not-an-app", Show);
if (enabled) app.MapGet("/maybe", Show);
app.MapDelete(prefix + "/id", Delete);
""",
        )
        self.write(
            "shop/Other.cs",
            """var app = new DifferentApp();
app.MapPost("reindex", () => 1);
""",
        )
        self.assertEqual(
            self.routes(self.index()),
            [
                ("route:PUT /v1/orders/{id}", 5),
                ("route:POST /reindex", 6),
            ],
        )

    def test_registration_extension_and_endpoint_class(self):
        self.write(
            "shop/Api.cs",
            """using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Routing;
using Microsoft.AspNetCore.Mvc;
using Ardalis.ApiEndpoints;
public class Auth : EndpointBaseAsync.WithoutRequest.WithActionResult {
    [HttpPost("api/signin")]
    public override Task HandleAsync() => SignIn();
}
public class Registration {
    public void AddRoute(IEndpointRouteBuilder routes) {
        routes.MapGet("api/types", async () => await Types()).Produces<Response>();
    }
    public void Wrong(Builder routes) { routes.MapDelete("no", Delete); }
}
""",
        )
        self.assertEqual(
            self.routes(self.index()), [("route:POST /api/signin", 6), ("route:GET /api/types", 11)]
        )

    def test_reassignment_invalidates_minimal_mapping(self):
        self.write(
            "shop/Program.cs",
            HOST
            + """var users = app.MapGroup("/users");
users = app.MapGroup("/other");
users.MapGet("/list", Show);
""",
        )
        self.assertEqual(self.routes(self.index()), [])

    @unittest.skipUnless(installed("yaml"), "Service manifest support")
    def test_cross_repo_client_verb_host_and_refresh(self):
        self.write(
            "contextvoyage.services.json",
            json.dumps({"services": [{"path": "shop", "name": "catalog", "hosts": ["shop.example"]}]}),
        )
        source = self.write("shop/Items.cs", MVC)
        self.write("other/Items.cs", MVC)
        self.write(
            "caller/orders.py",
            """def fetch(): return requests.get("https://shop.example/api/items/31")
def wrong_verb(): return requests.post("https://shop.example/api/items/31")
def wrong_host(): return requests.get("https://other.example/api/items/31")
def wrong_type(): return requests.get("https://shop.example/api/items/notanumber")
""",
        )
        db = self.index()

        def matches():
            return db.execute("""SELECT c.src,h.path FROM edges c JOIN edges h ON c.dst=h.src
                WHERE c.rel='http_client' AND h.rel='http_handler'""").fetchall()

        self.assertEqual(matches(), [("python:caller/orders.py.fetch", "shop/Items.cs")])
        client = "python:caller/orders.py.fetch"
        handler = db.execute("SELECT dst FROM edges WHERE rel='http_handler'").fetchone()[0]

        def path(index):
            return graph.run(index, "find_path", node=client, end=handler, direction="forward")["evidence"]

        self.assertEqual([r["line"] for r in path(db)], [1, 6])
        restricted = self.index()
        graph.restrict(restricted, ["caller"])
        self.assertFalse(path(restricted))
        self.assertFalse(self.routes(restricted))
        source.write_text(MVC.replace("api/items", "v2/items"))
        engine.index(db, self.root, code=True)
        self.assertEqual(matches(), [])
        self.assertEqual(self.routes(db), self.routes(self.index()))
        source.unlink()
        engine.index(db, self.root, code=True)
        self.assertEqual(matches(), [])


class RouteTable(unittest.TestCase):
    def test_published_observations_and_regression(self):
        root = Path(benchmark_aspnet.__file__).parent
        reports = [
            json.loads((root / ("aspnet_" + name + ".json")).read_text())
            for name in ("first", "default_tokens", "results")
        ]
        expected = benchmark_aspnet.runtime.manifest()["eShopOnWeb"]
        for report in reports:
            self.assertEqual(report["revision"], expected["revision"])
            self.assertEqual(set(report["projects"]), {"Web", "PublicApi"})
        for name, count in (("Web", 27), ("PublicApi", 8)):
            first, intermediate, current = [r["projects"][name] for r in reports]
            self.assertEqual(len(first["observed"]), count)
            self.assertEqual(first["matched"], 0)
            self.assertEqual(len(intermediate["extra"]), 25 if name == "Web" else 0)
            for run in (first, intermediate, current):
                self.assertEqual(run["observed"], first["observed"])
                actual = [["DV", *route.split(" ", 1)] for route in run["observed"]]
                for key, value in benchmark_aspnet.compare(actual, run["declarations"]).items():
                    self.assertEqual(run[key], value)
            self.assertEqual(current["matched"], count)
            self.assertFalse(current["extra"])
            self.assertEqual(current["dashboard_widths"], [1350, 390])

    def test_count_repeated_methods_and_extras_separately(self):
        actual = [["DV", "GET", "/a"], ["DV", "GET", "/a"], ["DV", "PUT", "/b"]]
        result = benchmark_aspnet.compare(actual, [{"route": r} for r in ("GET /a", "PUT /b", "POST /a")])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["missing"], ["GET /a"])
        self.assertEqual(result["extra"], ["POST /a"])

    def test_require_complete_probe_rows(self):
        for rows in ([], [["BOOT", "GET", "/a"]], [["DV", "x", "x"]], [["DV"]]):
            with self.assertRaises(ValueError):
                benchmark_aspnet.compare(rows, [])
