import {build} from 'esbuild';
import {copyFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const file=path=>fileURLToPath(new URL(path,import.meta.url));
await build({entryPoints:[file('./entry.mjs')],bundle:true,format:'esm',minify:true,outfile:file('../../src/forgepdm/web/vendor/three-viewer.js')});
await copyFile(file('./node_modules/three/LICENSE'),file('../../src/forgepdm/web/vendor/THREE-LICENSE.txt'));
