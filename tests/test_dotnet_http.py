"""Configuration and visibility controls for C# outbound HTTP links."""

import json
import unittest
from pathlib import Path

from benchmarks import benchmark_aspire
from contextvoyage import engine, graph
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed

HOST = """var builder = DistributedApplication.CreateBuilder(args);
var svc = builder.AddDotnetProject("stock-api", "../Inventory.API");
"""
REGISTER = """public static class Clients {
    public static void Register(this IHostApplicationBuilder builder) {
        builder.Services.AddHttpClient<Inventory>(o => o.BaseAddress = new("https+http://stock-api"))
            .AddApiVersion(1.0);
    }
}
"""
CLIENT = """namespace Example.Clients;
public class Inventory(HttpClient http) {
    private const string Location = "/Stocks/";
    public Task Read() => http.GetFromJsonAsync<Item[]>(Location);
    public Task Create() {
        var msg = new HttpRequestMessage(HttpMethod.Post, Location);
        return http.SendAsync(msg);
    }
}
"""
API = """public static class Endpoint {
    public static RouteGroupBuilder Declare(this IEndpointRouteBuilder routes) {
        var api = routes.MapGroup("/stocks").HasApiVersion(1.0);
        api.MapGet("/", List);
        api.MapPost("/", Create);
        return api;
    }
}
"""
USING = "global using Example.Clients;"
FILES = {
    "Host/Program.cs": HOST,
    "Inventory.API/Api.cs": API,
    "Web/Extensions.cs": REGISTER,
    "Web/Services/Api.cs": CLIENT,
    "Web/GlobalUsings.cs": USING,
}


@unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar")
class TypedClients(Workspace):
    def fixture(self):
        for path, contents in FILES.items():
            self.write("shop/" + path, contents)
        return self.index()

    def links(self, db):
        return db.execute("""SELECT c.line,c.dst,h.line FROM edges c JOIN edges h ON c.dst=h.src
            WHERE c.rel='http_client' AND h.rel='http_handler' ORDER BY c.line""").fetchall()

    def test_join_uses_both_sides_and_configuration(self):
        db = self.fixture()
        self.assertEqual(
            self.links(db),
            [
                (4, "service-http:GET stock-api/Stocks", 4),
                (7, "service-http:POST stock-api/Stocks", 5),
            ],
        )
        for row in db.execute("""SELECT src,rel,dst,path,line,digest FROM edges JOIN files USING(path)
                WHERE rel IN ('http_client','http_handler')"""):
            proof = graph.fact(db, row, {})["configuration"]
            self.assertEqual(
                [(p["path"], p["line"]) for p in proof],
                [("shop/Host/Program.cs", 2), ("shop/Web/Extensions.cs", 3), ("shop/Web/GlobalUsings.cs", 1)],
            )
        graph.restrict(db, ["shop/Inventory.API", "shop/Web"])
        self.assertFalse(self.links(db))
        self.assertFalse(
            db.execute("SELECT 1 FROM edges WHERE rel IN ('http_client','http_handler')").fetchall()
        )

    def test_reassignments_or_missing_proof_clear_links(self):
        db = self.fixture()
        for path, original, variants in (
            (
                "Web/Extensions.cs",
                REGISTER,
                [
                    REGISTER.replace("builder.Services", "lib.Services"),
                    REGISTER.replace(".AddApiVersion(1.0)", ".ConfigureHttpClient(Update)"),
                    REGISTER.replace("new(", "GetAddress("),
                    REGISTER.replace("stock-api", "other-api"),
                    REGISTER.replace("builder.Services", "if(flag) builder.Services"),
                    REGISTER.replace("IHostApplicationBuilder", "OtherBuilder"),
                    REGISTER.replace("stock-api", "example:secret@stock-api"),
                    REGISTER + REGISTER.replace("class Clients", "class MoreClients"),
                ],
            ),
            (
                "Host/Program.cs",
                HOST,
                [
                    HOST.replace("../Inventory.API", "../../other"),
                    HOST.replace("DistributedApplication", "Something"),
                    HOST.replace("var svc", "builder = Another(); var svc"),
                    HOST + HOST.splitlines()[1].replace("svc", "also"),
                    HOST.replace("Inventory.API", "Other.API"),
                ],
            ),
            ("Web/GlobalUsings.cs", USING, ["using Example.Clients;", "global using Hidden.Clients;"]),
            (
                "Web/Services/Api.cs",
                CLIENT,
                [
                    CLIENT.replace("HttpClient", "Other.Client"),
                    CLIENT.replace('Location = "/Stocks/"', "Location = Dynamic()"),
                    CLIENT.replace("private const", "private"),
                    CLIENT.replace("var msg", "http.BaseAddress = Other(); var msg"),
                ],
            ),
            (
                "Inventory.API/Api.cs",
                API,
                [
                    API.replace('"/stocks"', "route"),
                    API.replace("HasApiVersion(1.0)", 'WithPrefix("/elsewhere")'),
                    API.replace("HasApiVersion(1.0)", "HasApiVersion(unknown)"),
                    API.replace("IEndpointRouteBuilder", "FakeBuilder"),
                ],
            ),
        ):
            for updated in variants:
                with self.subTest(path=path, updated=updated):
                    self.write("shop/" + path, updated)
                    engine.index(db, self.root, code=True)
                    self.assertEqual(self.links(db), [])
            self.write("shop/" + path, original)
            engine.index(db, self.root, code=True)
            self.assertEqual(len(self.links(db)), 2)
        (self.root / "shop/Host/Program.cs").unlink()
        engine.index(db, self.root, code=True)
        self.assertFalse(self.links(db))

    def test_foreign_projects_and_ambiguous_declarations(self):
        db = self.fixture()
        duplicate = self.write(
            "shop/Web/Services/Other.cs", CLIENT.replace("Example.Clients", "Other.Clients")
        )
        engine.index(db, self.root, code=True)
        self.assertFalse(self.links(db))
        duplicate.unlink()
        p = self.write("other/Host/Program.cs", HOST)
        engine.index(db, self.root, code=True)
        self.assertFalse(self.links(db))
        p.unlink()
        self.write("shop/Inventory.API/V2.cs", API.replace("Endpoint ", "V2 ").replace("1.0", "2.0"))
        engine.index(db, self.root, code=True)
        self.assertFalse(self.links(db))

    def test_ignore_mutated_request_and_shadowed_http_client(self):
        for code in (
            "msg.Method=HttpMethod.Put;",
            "msg.RequestUri=GetUri();",
            "msg = Next();",
            "Mutate(msg);",
        ):
            self.write(
                "shop/Web/Services/Api.cs",
                CLIENT.replace("return http.", code + " return http.").replace("Read()", "Read(Fake http)"),
            )
            for path, contents in FILES.items():
                if path != "Web/Services/Api.cs":
                    self.write("shop/" + path, contents)
            self.assertFalse(self.links(self.index()))

    def test_literal_url_omits_query_fragment_credentials(self):
        self.write(
            "shop/Use.cs",
            """class Caller(HttpClient http) {
            Task List() => http.GetAsync("https://service/stocks?q=private#x");
            Task Other() => http.GetAsync("https://user:pass@service/stocks");
            Task Bad() => thing.PostAsync("https://service/stocks");
        }""",
        )
        self.write("service/Controller.cs", API)
        db = self.index()
        urls = db.execute("SELECT dst FROM edges WHERE dst LIKE 'url:%'").fetchall()
        self.assertEqual(urls, [("url:https://service/stocks",)])
        self.assertEqual(self.links(db), [(2, "service-http:GET service/stocks", 4)])

    @unittest.skipUnless(installed("yaml"), "Service manifest")
    def test_explicit_host_conflict_blocks_aspire_inference(self):
        self.write(
            "contextvoyage.services.json", json.dumps({"services": [{"name": "stock-api", "path": "another"}]})
        )
        self.write("another/Other.cs", API)
        self.assertFalse(self.links(self.fixture()))


class RecordedClients(unittest.TestCase):
    def test_eshop_source_results(self):
        folder = Path(benchmark_aspire.__file__).parent
        first, replay = [
            json.loads((folder / ("aspire_" + name + ".json")).read_text()) for name in ("first", "results")
        ]
        self.assertEqual(first["revision"], benchmark_aspire.SPEC["revision"])
        self.assertEqual(first["revision"], replay["revision"])
        self.assertEqual(len(first["cases"]), 4)
        self.assertEqual(len(replay["cases"]), 4)
        self.assertEqual(len(replay["routes"]), 10)
        self.assertEqual(replay["other_pairs"], 0)
        self.assertEqual(replay["dashboard_widths"], [1350, 390])
        for prior, current in zip(first["cases"], replay["cases"]):
            self.assertFalse(prior["observed"])
            for field in ("path", "line", "verb", "provider", "provider_line"):
                self.assertEqual(prior[field], current[field])
            self.assertTrue(current["matched"])
            ((node, handler, line, citations),) = current["observed"]
            self.assertEqual(handler, current["provider"])
            self.assertEqual(line, current["provider_line"])
            self.assertTrue(node.startswith("service-http:" + current["verb"] + " "))
            self.assertEqual(
                {Path(item["path"]).name for item in citations},
                {"AppHost.cs", "Extensions.cs", "GlobalUsings.cs"},
            )
