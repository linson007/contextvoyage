"""Positive, invalidation, ambiguity and access controls for framework links."""

import json
import sqlite3
import unittest
from pathlib import Path

from benchmarks import benchmark_injections
from benchmarks import benchmark_spring_runtime as runtime
from contextvoyage import engine, graph, impact, web
from tests.test_enterprise_validation import Workspace
from tests.test_service_links import installed


class Injection(Workspace):
    def links(self, db):
        return list(db.execute("SELECT src,dst FROM edges WHERE rel='injects' ORDER BY 1,2"))

    def detail(self, db, start, end):
        result = graph.run(db, "find_path", node=start, end=end, direction="forward")
        self.assertTrue(result["path_found"])
        (evidence,) = result["evidence"]
        self.assertEqual(
            (evidence["provenance"], evidence["relation"], evidence["confidence"]["score"]),
            ("inferred", "injects", 2),
        )
        info = evidence["injection"]
        self.assertEqual(len(info["provider"]["digest"]), 64)
        return info

    def test_fastapi_chain_and_aliases(self):
        self.write(
            "x/api/routes.py",
            """from fastapi import APIRouter, Depends as D
from typing import Annotated as A
from .services import session as db, Config
router=APIRouter()
Auth=A[str,D(db)]
@router.get("/",dependencies=[D(Config)])
async def home(user: Auth, opts:A[Config,D()]):
    pass
def other(x=D(db)): pass
""",
        )
        service = self.write(
            "x/api/services.py",
            """import fastapi as f
class Config: pass
def connect(): pass
def session(client=f.Depends(dependency=connect)): pass
""",
        )
        db = self.index()
        route = "python:x/api/routes.py.home"
        name = "python:x/api/services.py."
        self.assertEqual(graph.index_status(db)["framework_injections"], {"fastapi": 4})
        self.assertEqual(self.detail(db, route, name + "session")["kind"], "Depends")
        self.assertEqual(
            len(
                graph.run(db, "find_path", node=route, end=name + "connect", direction="forward")["evidence"]
            ),
            2,
        )
        self.assertIn(name + "connect", impact.path_nodes(db, ["x/api/services.py"]))
        service.write_text("class Config: pass")
        engine.index(db, self.root, code=True)
        self.assertEqual(self.links(db), [(route, name + "Config")] * 2)
        self.assertEqual(self.links(db), self.links(self.index()))
        self.assertEqual(engine.index(db, self.root, code=True)["reindexed"], 0)

    def test_fastapi_unrelated_shadowed_and_ambiguous(self):
        for i, extra in enumerate(["def Depends(x): pass", "app = object()", "from other import Depends"]):
            self.write(
                f"x/api{i}.py",
                f"""from fastapi import FastAPI,Depends
app=FastAPI()
def local():pass
{extra}
@app.get("/")
def fn(a=Depends(local)):pass
""",
            )
        self.write(
            "x/client.py",
            """from fastapi import FastAPI,Depends
from svc import get
app=FastAPI()
@app.get("/")
def fn(user=Depends(get)): pass
""",
        )
        self.write("y/svc.py", "def get(): pass")
        db = self.index()
        self.assertFalse(self.links(db))
        self.write("x/svc.py", "def get(): pass")
        self.write("x/src/svc.py", "def get(): pass")
        engine.index(db, self.root)
        self.assertFalse(self.links(db))

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_typescript"), "TypeScript grammar")
    def test_nest_tokens_exports_and_provider_removal(self):
        self.write("x/lib/store.ts", "export class Store {}")
        config = self.write(
            "x/lib/module.ts",
            """import { Module } from '@nestjs/common'
import { Store as Real } from './store.js'
@Module({providers:[{ provide:'DB', useClass:Real }],exports:['DB']})
export class Library {}
""",
        )
        self.write(
            "x/api/users.ts",
            """import {Module,Controller,Inject as Token} from '@nestjs/common'
import {Library} from '../lib/module'
@Controller() class Users { constructor(@Token('DB') readonly store: unknown){} }
@Module({imports:[Library], controllers:[Users]}) class UsersModule{}
""",
        )
        db = self.index()
        src = "typescript:x/api/users.ts.Users"
        dst = "typescript:x/lib/store.ts.Store"
        info = self.detail(db, src, dst)
        self.assertEqual((info["kind"], info["registration"]["line"]), ("useClass", 3))
        self.assertEqual(graph.index_status(db)["framework_injections"], {"nestjs": 1})
        graph.restrict(db, ["x/api"])
        self.assertFalse(self.links(db))
        self.assertNotIn("framework_injections", graph.index_status(db))
        self.assertFalse(db.execute("SELECT 1 FROM bindings WHERE role LIKE 'di_proof%'").fetchone())
        self.assertFalse(db.execute("SELECT 1 FROM words WHERE node=?", (dst,)).fetchone())
        db = self.index()
        config.write_text(config.read_text().replace("exports:['DB']", "exports:[]"))
        engine.index(db, self.root, code=True)
        self.assertFalse(self.links(db))

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_typescript"), "TypeScript grammar")
    def test_nest_module_scope_and_multiple_providers(self):
        code = """import { Module, Injectable } from '@nestjs/common';
@Injectable() class Catalog {}
@Injectable() class Order { constructor(private svc: Catalog) {} }
@Module({providers:[Order, Catalog]}) class Main {}
"""
        file = self.write("x/order.ts", code)
        db = self.index()
        self.assertEqual(len(self.links(db)), 1)
        for variant in (
            code.replace("Order, Catalog", "Order, Catalog, Catalog"),
            code.replace("Order, Catalog", "Order") + "@Module({providers:[Catalog]}) class Other {}",
            code.replace("@nestjs/common", "other"),
        ):
            file.write_text(variant)
            engine.index(db, self.root, code=True)
            self.assertFalse(self.links(db))

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar")
    def test_dotnet_direct_and_managed_replacement(self):
        self.write(
            "shop/Types.cs",
            """namespace Shop;
public interface IStore {}
public class Database : IStore {}
public class Cached : IStore { public Cached(Database inner){} }
public class Cart(IStore store) {}
public class Multiple { public Multiple(){} public Multiple(IStore s){} }
""",
        )
        program = self.write(
            "shop/Program.cs",
            """using Shop;
var builder = WebApplication.CreateBuilder(args);
builder.Services.AddScoped<IStore, Cached>();
builder.Services.AddSingleton<Database>();
""",
        )
        work = web.Workspace(self.home / "workspace", demo=False)
        key = work.add(self.root, {})["key"]
        db = sqlite3.connect(work.home / (key + ".sqlite"))
        self.addCleanup(db.close)
        node = "csharp:shop/Types.cs.Shop."
        info = self.detail(db, node + "Cart", node + "Cached")
        self.assertEqual((info["kind"], info["registration"]["line"]), ("AddScoped", 3))
        self.assertEqual(self.detail(db, node + "Cached", node + "Database")["kind"], "AddSingleton")
        self.assertEqual(len(self.links(db)), 2)
        self.assertEqual(impact.path_nodes(db, ["shop/Program.cs"]), {node + "Cart", node + "Cached"})
        program.write_text(
            program.read_text().replace("AddScoped<IStore, Cached>", "AddTransient<IStore, Database>")
        )
        work.change("refresh", key, "", {})
        self.assertEqual(self.detail(db, node + "Cart", node + "Database")["kind"], "AddTransient")
        self.assertEqual(self.links(db), self.links(self.index()))

    @unittest.skipUnless(installed("tree_sitter", "tree_sitter_c_sharp"), "C# grammar")
    def test_dotnet_distractors_duplicates_and_factories(self):
        self.write(
            "shop/Types.cs",
            """namespace App {
public interface IClock {}
public class Time : IClock {}
public class Handler {public Handler(IClock clock){}}
}""",
        )
        code = """using App;
class Startup {
  public void ConfigureServices(IServiceCollection services){
    // services.AddTransient<IClock,Time>();
    var ignored="services.AddTransient<IClock,Time>();";
    services.AddScoped<IClock,Time>();
  }
}"""
        registry = self.write("shop/App.cs", code)
        db = self.index()
        self.assertEqual(len(self.links(db)), 1)
        for variant in [
            code.replace("IServiceCollection", "Other"),
            code.replace("services.AddScoped", "if (enabled) services.AddScoped"),
            code.replace(
                "services.AddScoped", "services.AddSingleton<IClock>(x => new Time()); services.AddScoped"
            ),
            code.replace("using App;", "using Unrelated;"),
        ]:
            registry.write_text(variant)
            engine.index(db, self.root, code=True)
            self.assertFalse(self.links(db))

    def test_source_reports(self):
        folder = Path(benchmark_injections.__file__).parent
        report = json.loads((folder / "injection_results.json").read_bytes())["projects"]
        self.assertEqual(set(report), set(benchmark_injections.PROJECTS))
        for key, project in report.items():
            spec = benchmark_injections.PROJECTS[key]
            self.assertEqual(project["revision"], spec["revision"])
            self.assertEqual(project["dashboard_widths"], [1350, 390])
            self.assertEqual(project["errors"], 0)
            self.assertEqual(
                project["cases"],
                [
                    dict(source=src, line=line, target=dst, matched=True)
                    for _, line, src, _, _, dst, *_ in spec["cases"]
                ],
            )

    def test_runtime_reports(self):
        folder = Path(runtime.__file__).parent
        cases = runtime.pins()
        with self.assertRaises(ValueError):
            runtime.verify(b"wrong", runtime.PINS)
        for name, score in [("runtime_first", 6), ("runtime_results", 9)]:
            report = json.loads((folder / (name + ".json")).read_bytes())
            self.assertEqual(report["inputs_sha256"], runtime.PINS)
            self.assertEqual(set(report["projects"]), set(cases))
            self.assertEqual(sum(item["matched"] for item in report["projects"].values()), score)
            for key, item in report["projects"].items():
                self.assertEqual(item["revision"], cases[key]["revision"])
                self.assertEqual(item["boot"], cases[key]["boot"])
                self.assertEqual(
                    [(r["owner"], r["line"]) for r in item["results"]],
                    [(owner, line) for _, owner, _, lines in cases[key]["sites"] for line in lines],
                )
                if name == "runtime_results":
                    self.assertEqual(item["dashboard_widths"], [1350, 390])
                    self.assertTrue(all(row["runtime"] == row["predicted"] for row in item["results"]))
