"""Instrument the disposable package test, leaving its original assertions intact."""
from pathlib import Path
import os
import sys

fixture = Path(sys.argv[1])
source = fixture.read_text()


def insert(marker, code):
    global source
    if source.count(marker) != 1:
        raise ValueError(marker)
    source = source.replace(marker, code + marker)


if os.environ.get("NATIVE_AUDIT_STATIC")=="1":
    insert("buildDirectory: './dist',", "static: {routes: 'all'}, ")

insert("elysiaAot: true", "nativeAssets:[{import:'./probe.node',env:'AUDIT_NODE'}], ")
insert("await writeAcceptanceApp(appRoot);", """
            await writeFile(join(appRoot,'probe.c'), '#include <node_api.h>\\nNAPI_MODULE_INIT(){napi_value v; napi_create_int32(env,42,&v); napi_set_named_property(env,exports,"answer",v); return exports;}');
            await runProcess(['cc','-I',process.env.NODE_INCLUDE!,'-shared','-fPIC','probe.c','-o','probe.node'],{cwd:appRoot});
            """)
insert(".get('/api/recover'", """
    .get('/api/addon',()=>({answer:require(process.env.AUDIT_NODE).answer}))
    """)
insert("const outputs = await Promise.all(", """
            const target=process.env.NATIVE_AUDIT_DIR!;
            for(const file of aot ? ['compiled-server','compiled-server.aot','compiled-server.aot.json'] : ['compiled-server']){
                const dest=join(target,aot ? file.replace('compiled-server','aot'):'jit');
                await copyFile(join(appRoot,file),dest);
                if(file==='compiled-server')await chmod(dest,0o755);
            }
            """)
fixture.write_text(source)
