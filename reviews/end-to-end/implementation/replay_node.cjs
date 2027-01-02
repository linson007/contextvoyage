// Internal client for replay_node.py. The launcher passes generated fixture data only.
const fs=require("node:fs");
const assert=require("node:assert/strict");
const Ajv=require("ajv");
const {Client}=require("@modelcontextprotocol/sdk/client/index.js");
const {StdioClientTransport}=require("@modelcontextprotocol/sdk/client/stdio.js");
const {LATEST_PROTOCOL_VERSION}=require("@modelcontextprotocol/sdk/types.js");
const path=require("node:path");

const {profiles,params,schemas}=JSON.parse(fs.readFileSync(0,"utf8"));

async function run({config,tools}) {
  const {command,args}=config;
  assert.equal(path.resolve(command),process.argv[2]);
  assert.deepEqual(args.slice(0,3),["-I","-m","contextvoyage"]);
  const validator=new Ajv({strict:false});
  const client=new Client({name:"commerce-local",version:"1"},{capabilities:{}});
  const transport=new StdioClientTransport({command,args,cwd:process.cwd(), env:{
    HOME:process.env.HOME, PATH:process.env.PATH, XDG_CONFIG_HOME:process.env.XDG_CONFIG_HOME,
    GIT_CONFIG_NOSYSTEM:"1", GIT_CONFIG_GLOBAL:"/dev/null", PYTHONHASHSEED:"0",
  }});
  let protocol;
  transport.setProtocolVersion=version=>{protocol=version;};
  try {
    await client.connect(transport);
    assert.equal(client.getServerVersion().name,"contextvoyage");
    assert.ok(client.getServerCapabilities().tools);
    const listing=await client.listTools();
    assert.deepEqual(listing.tools.map(item=>item.name).sort(),tools);
    for(const {name,inputSchema} of listing.tools){
      assert.deepEqual(inputSchema,schemas[name]);
      const valid=validator.compile(inputSchema);
      assert.ok(valid(params[name]),name);
      assert.ok(!valid({...params[name],invalid_parameter:true}));
    }
    const call=(name,data=params[name])=>client.callTool({name,arguments:data});
    // All failures must be recoverable in the original session.
    await assert.rejects(call("unknown_name",{}),err=>err.code===-32602);
    const answers={};let rejected=0;
    for(let i=0;i<tools.length;i+=6){
      const entries=tools.slice(i,i+6);
      await Promise.all(entries.map(async name=>{
        const bad=await call(name,{...params[name],invalid_parameter:true});
        assert.equal(bad.isError,true,name);
        rejected++;
        const res=await call(name);
        const item=res.content[0];
        assert.equal(item.type,"text");
        if(name==="discover"){
          assert.equal(res.isError,true);
          assert.ok(item.text.includes("No visible semantic vectors"));
          answers[name]={diagnostic:"vectors unavailable"};
        }else{
          assert.ok(!res.isError,name);
          answers[name]=JSON.parse(item.text);
        }
      }));
    }
    await client.ping();
    return {protocol,invalid_arguments:rejected,answers};
  }finally{await client.close()}
}
(async()=>{
  const replies={};
  for(const [name,spec] of Object.entries(profiles))replies[name]=await run(spec);
  const sdk=JSON.parse(fs.readFileSync(path.resolve(path.dirname(require.resolve("@modelcontextprotocol/sdk/client/index.js")),"../../../package.json"),"utf8"));
  console.log(JSON.stringify({node:process.version,sdk:sdk.version,ajv:require("ajv/package.json").version,
    offered:LATEST_PROTOCOL_VERSION,replies}));
})().catch(e=>{console.error(e.code,e.message.slice(0,180));process.exitCode=1;});
