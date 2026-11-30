// Exact-source, authenticated assembly inspection. No tokens in URLs/storage.
export function modelViewer({api,el}) {
  let epoch=0,abort,dispose;
  function reset(){epoch++;abort?.abort();dispose?.();dispose=null;}
  async function open(host,file){
    reset(); const generation=epoch; abort=new AbortController(); const signal=abort.signal;
    host.replaceChildren(el('p',{},'Loading 3D preview…'));
    try{
      const metadata=await api.request(`/files/${encodeURIComponent(file.id)}/model-preview`,{signal});
      if(generation!==epoch || !host.isConnected)return;
      if(metadata.source_content_hash!==file.content_hash || metadata.byte_size>50*1024*1024)throw Error('Preview identity mismatch');
      const token=api.token;
      const response=await fetch(`/api/v1/files/${encodeURIComponent(file.id)}/model-preview/content`,{headers:{Authorization:`Bearer ${token}`},signal,cache:'no-store',credentials:'omit',redirect:'error'});
      if(generation!==epoch || !host.isConnected)return;
      if(response.status===401 && token===api.token)api.onExpired();
      if(!response.ok)throw Error('3D preview unavailable');
      const chunks=[];let size=0;const reader=response.body.getReader();
      try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>metadata.byte_size){await reader.cancel();throw Error('Preview exceeds declared size');}chunks.push(value);}}finally{reader.releaseLock();}
      const bytes=new Uint8Array(size);let offset=0;for(const c of chunks){bytes.set(c,offset);offset+=c.length;}
      const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('');
      if(hash!==metadata.content_hash || size!==metadata.byte_size)throw Error('Preview integrity check failed');
      const T=await import('./vendor/three-viewer.js');
      if(generation!==epoch || !host.isConnected)return;
      const manager=new T.LoadingManager();manager.setURLModifier(()=>{throw Error('External preview resources forbidden');});
      const gltf=await new T.GLTFLoader(manager).parseAsync(bytes.buffer,'');
      if(generation!==epoch){gltf.scene.traverse(o=>{o.geometry?.dispose();});return;}
      const scene=new T.Scene();scene.background=new T.Color(0xf0f2f5);
      const model=gltf.scene;scene.add(model);
      model.traverse(o=>{if(o.geometry){o.geometry.computeVertexNormals();o.material=o.material.clone();}});
      const box=new T.Box3().setFromObject(model),center=box.getCenter(new T.Vector3()),radius=Math.max(box.getSize(new T.Vector3()).length()/2,0.001);
      model.position.sub(center);
      const camera=new T.PerspectiveCamera(45,1,radius/10000,radius*100);
      const renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));
      const canvas=renderer.domElement;canvas.setAttribute('aria-label','Interactive 3D assembly');
      const viewport=el('div',{class:'model-viewport'},canvas),tree=el('div',{class:'model-tree'}),details=el('p',{},'Select a component to inspect it.');
      const controls=new T.OrbitControls(camera,canvas);controls.enableDamping=true;
      scene.add(new T.HemisphereLight(0xffffff,0x666666,1.2));const light=new T.DirectionalLight(0xffffff,1.5);light.position.set(2,4,3);scene.add(light);
      let dirty=true;controls.addEventListener("change",()=>{dirty=true;});
      let selected;const ray=new T.Raycaster(),pointer=new T.Vector2(),entries=[];
      function choose(entry){dirty=true;selected=entry;for(const e of entries)e.button?.setAttribute('aria-pressed',String(e===entry));for(const e of entries)e.object.traverse(o=>{if(o.isMesh)o.material.emissive?.setHex(e===entry?0x303060:0);});details.textContent=entry?`${entry.info.item_number || entry.info.label}${entry.info.revision_label?' · Rev '+entry.info.revision_label:''} — ${entry.info.description || ''}`:'Select a component to inspect it.';}
      function fit(axis=[1,0.7,1]){dirty=true;camera.position.set(...axis).normalize().multiplyScalar(radius*3);controls.target.set(0,0,0);camera.lookAt(controls.target);controls.update();}
      const folders=new Map();
      function folder(path){if(!path)return tree;if(folders.has(path))return folders.get(path);const parts=path.split('/'),name=parts.pop(),parent=folder(parts.join('/'));const group=el('details',{open:true},el('summary',{},name));parent.append(group);folders.set(path,group);return group;}
      function visible(entry,value){dirty=true;entry.object.visible=value;entry.check.checked=value;}
      for(let i=0;i<metadata.nodes.length;i++){
        const info=metadata.nodes[i],object=model.children[i];if(!object)throw Error('Occurrence count mismatch');
        const entry={info,object};entries.push(entry);
        const check=el('input',{type:'checkbox',checked:true,onChange:()=>{object.visible=check.checked;dirty=true;}});
        entry.check=check;entry.button=el('button',{class:'secondary',onClick:()=>choose(entry),'aria-pressed':'false'},info.item_number?`${info.item_number} Rev ${info.revision_label} · ${info.label}`:info.label);folder(info.path.split('/').slice(0,-1).join('/')).append(el('div',{},check,entry.button));
      }
      const buttons=el('div',{class:'model-controls'});
      for(const [label,fn] of [['Fit / reset',()=>fit()],['Front',()=>fit([0,0,1])],['Top',()=>fit([0,1,0.001])],['Right',()=>fit([1,0,0])],['Hide selected',()=>{if(selected)visible(selected,false);}],['Isolate',()=>{if(selected)for(const e of entries)visible(e,e===selected);}],['Show all',()=>{for(const e of entries)visible(e,true);for(const check of tree.querySelectorAll('input'))check.checked=true;}],['Fullscreen',()=>viewport.requestFullscreen?.()]])buttons.append(el('button',{class:'secondary',onClick:fn},label));
      host.replaceChildren(el('p',{},`${file.original_filename} · Tessellated snapshot preview`),buttons,el('div',{class:'model-layout'},viewport,tree),details);
      const resize=()=>{dirty=true;const w=viewport.clientWidth||600,h=viewport.clientHeight||420;renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();};
      const observer=new ResizeObserver(resize);observer.observe(viewport);resize();fit();
      const pick=event=>{const rect=canvas.getBoundingClientRect();pointer.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);ray.setFromCamera(pointer,camera);const hits=ray.intersectObjects(entries.filter(e=>e.object.visible).map(e=>e.object),true);if(hits.length)choose(entries.find(e=>{let o=hits[0].object;while(o){if(o===e.object)return true;o=o.parent;}return false;}));};
      let down;const press=e=>{down=[e.clientX,e.clientY];};const release=e=>{if(down && Math.hypot(e.clientX-down[0],e.clientY-down[1])<4)pick(e);down=null;};canvas.addEventListener('pointerdown',press);canvas.addEventListener('pointerup',release);
      const lost=event=>{event.preventDefault();reset();host.replaceChildren(el('p',{},'3D graphics context lost. Reopen the preview to retry.'));};canvas.addEventListener('webglcontextlost',lost);
      renderer.setAnimationLoop(()=>{controls.update();if(dirty){renderer.render(scene,camera);dirty=false;}});
      dispose=()=>{renderer.setAnimationLoop(null);observer.disconnect();controls.dispose();canvas.removeEventListener('pointerdown',press);canvas.removeEventListener('pointerup',release);canvas.removeEventListener('webglcontextlost',lost);model.traverse(o=>{o.geometry?.dispose();if(o.material)o.material.dispose();});renderer.dispose();};
    }catch(error){if(generation===epoch && host.isConnected)host.replaceChildren(el('p',{},error.status===404?'No 3D preview available for this snapshot.':error.message || '3D preview unavailable'));}
  }
  return {open,reset};
}
