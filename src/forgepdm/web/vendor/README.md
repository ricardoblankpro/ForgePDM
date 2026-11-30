# Three.js viewer bundle

Three.js **0.187.0**, MIT licensed; see THREE-LICENSE.txt.
Source: https://github.com/mrdoob/three.js

The bundle exports Three.js, OrbitControls and GLTFLoader. It includes no CAD
conversion service or remote runtime dependency. Rebuild from the repository root:

```sh
npm ci --prefix tools/viewer --ignore-scripts
npm run --prefix tools/viewer build
```

The lockfile pins Three.js and esbuild. Rebuild and compare the bundle before
upgrading either dependency. The original application controls live in the web
model-preview module, outside this third-party bundle.
