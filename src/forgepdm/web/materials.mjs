import {createRevision} from "./reliability.mjs";
import {formatMass} from "./mass-display.mjs";
// Simple catalog descriptions and revision-bound material selection.
export function materialsUI({api, el, button: makeButton, state, descriptionSaved, classification}) {
  const button=(label,action)=>makeButton(label,action,{class:"secondary"});
  const error=(host,e)=>host.append(el("p",{role:"alert"},e.message));
  function field(label,value="") {
    const input=el("input",{value,maxlength:"1000"});
    return {input,node:el("label",{},label,input)};
  }
  async function render(host,item,revision) {
    host.classList.add("material-panel");
    let standardMassPanel=null;
    try {
      if(item.number.startsWith("S")) {
        const massHost=el("div");standardMassPanel=massHost;
        const path=`/revisions/${revision.id}/reference-mass`;
        const [mass,checkout]=await Promise.all([api.request(path),api.request(`/revisions/${revision.id}/checkout`)]);
        if(!host.isConnected)return;
        const label={supplier_reference:"Supplier reference",cad_estimate:"Estimated from CAD",manual:"Manual entry"}[mass.status];
        massHost.replaceChildren(el("h3",{},"Standard part mass"),el("p",{},mass.mass_kg!=null?`${formatMass(mass.mass_kg, 3)} g per piece`:`Mass unavailable: ${mass.reason}`));
        if(label)massHost.append(el("p",{},label));
        if(mass.status==="supplier_reference")massHost.append(el("p",{},`${mass.supplier} · ${mass.source_article} · retrieved ${mass.retrieved_at.slice(0,10)}`),el("a",{href:mass.source_url,target:"_blank",rel:"noopener noreferrer"},"Supplier source"));
        if(mass.status==="cad_estimate")massHost.append(el("p",{},`Reference density: ${mass.density_reference.density_kg_m3} kg/m³ (${mass.density_reference.name}); ${mass.thread_mode} threads. Actual fastener mass may differ.`));
        if(mass.status==="manual"&&mass.note)massHost.append(el("p",{},mass.note));
        const editable=revision.lifecycle_state==="working"&&checkout?.user_id===state.user?.id;
        if(editable) {
          if(mass.status!=="supplier_reference")massHost.append(button("Find reference mass",async()=>{try{await api.request(path+"/lookup",{method:"POST",body:{}});await render(host,item,revision);}catch(e){error(host,e);}}));
          if(mass.status!=="supplier_reference") {
            const value=field("Mass per piece (g)",mass.status==="manual"?(mass.source_mass||String(Number(mass.mass_kg)*1000)):"");
            const note=field("Mass note (optional)",mass.note||"");
            value.input.inputMode="decimal";value.input.maxLength=100;note.input.maxLength=500;
            massHost.append(el("details",{},el("summary",{},"Enter mass manually"),value.node,note.node,button("Save manual mass",async()=>{
              try{if(!value.input.value.trim())throw new Error("Enter mass per piece in grams.");await api.request(path+"/fallback",{method:"PUT",body:{method:"manual",mass_g:value.input.value.trim(),note:note.input.value,expected_token:mass.token}});await render(host,item,revision);}catch(e){error(host,e);}
            })));
            if(!mass.mass_kg)massHost.append(el("p",{},"FreeCAD can estimate mass from a recognized selected material when you upload or associate a fastener."));
          }
        } else if(revision.lifecycle_state==="working") {
          massHost.append(el("p",{},"Acquire a Working checkout to save mass."),button("Acquire checkout",async()=>{try{await api.request(`/revisions/${revision.id}/checkout`,{method:"POST"});await render(host,item,revision);}catch(e){error(host,e);}}));
        } else if(revision.lifecycle_state==="released")massHost.append(el("p",{},"Create a new S revision to change mass."));
        if(state.user?.role==="admin") {
          const upload=el("input",{type:"file",accept:".csv,text/csv"});
          massHost.append(el("label",{},"Import supplier reference CSV",upload));
          upload.addEventListener("change",async()=>{try{const file=upload.files[0];if(!file)return;if(file.size>1024*1024)throw new Error("CSV must be at most 1 MiB");const result=await api.request("/reference-masses/import",{method:"POST",body:{csv_text:await file.text()}});massHost.append(el("p",{},`Imported ${result.imported} reference records. Use Find reference mass on a checked-out S revision to adopt one.`));}catch(e){error(host,e);}});
        }
      }
      const path=`/revisions/${revision.id}/description`;
      const [current,checkout]=await Promise.all([api.request(path),api.request(`/revisions/${revision.id}/checkout`)]);
      if(!host.isConnected)return;
      const series=item.number[0];
      const editable=revision.lifecycle_state==="working"&&checkout?.user_id===state.user?.id;
      host.replaceChildren(el("h3",{},"Description"),el("p",{},current.description ? (revision.localized_description?.text||current.description) : "No description assigned."),el("p",{},"Original source: "+current.description));
      if(["P","A","S"].includes(series))classification?.(host,revision,editable);
      if(standardMassPanel)host.append(standardMassPanel);
      host.append(el("p",{},"Source: "+(current.origin||"manual")));
      if(current.physical_material)host.append(el("p",{},`Physical material: ${current.physical_material.name} · ${current.physical_material.density_kg_m3} kg/m³`));
      if(series==="P"){
        const mass=await api.request(`/revisions/${revision.id}/mass`);
        host.append(el("p",{},mass.mass_kg!=null?`Uploaded mass: ${formatMass(mass.mass_kg)} kg`:`Mass unavailable: ${mass.reason}`));
      }
      if(series==="A") {
        const mass=await api.request(`/revisions/${revision.id}/assembly-mass`);
        if(!host.isConnected)return;
        host.append(el("h3",{},"Assembly mass"),el("p",{},mass.mass_kg!=null?`Total: ${formatMass(mass.mass_kg)} kg`:`Total unavailable. Known subtotal: ${formatMass(mass.known_mass_kg)} kg`),el("p",{},"Calculated from the stored engineering BOM and published component masses. Local CAD edits are not included."));
        if(mass.contains_cad_estimates)host.append(el("p",{},"Includes estimated fastener mass from CAD."));
        for(const issue of mass.issues)host.append(el("p",{},`${issue.item_number}-${issue.revision_label} × ${issue.quantity}: ${issue.reason}`));
        host.append(button("Refresh mass",()=>render(host,item,revision)));
      }
      if(series==="M"&&!current.physical_material)host.append(el("p",{},"For automatic part mass, use Link Physical Material in FreeCAD."));
      if(!["P","A","M","S"].includes(series))return;
      if(!editable) {
        host.append(el("p",{},revision.lifecycle_state==="working"?"Acquire a checkout to edit.":"Create a new revision to change this description."));
        if(revision.lifecycle_state==="working")host.append(button("Acquire checkout",async()=>{try{await api.request(`/revisions/${revision.id}/checkout`,{method:"POST"});await render(host,item,revision);}catch(e){error(host,e);}}));
        if(revision.lifecycle_state==="released")host.append(button("Create new revision",async()=>{try{const r=await createRevision(api,item.id,revision.id,()=>window.prompt("Revision change note"));if(!r)return;location.hash=new URLSearchParams({item:item.id,revision:r.id}).toString();}catch(e){error(host,e);}}));
        return;
      }
      async function save(description,material_revision_id=null) {
        try{const saved=await api.request(path,{method:"PUT",body:{description,material_revision_id,expected_token:current.token}});descriptionSaved?.(revision,saved);await render(host,item,revision);}catch(e){error(host,e);}
      }
      if(series==="S"&&item.standard_specification){host.append(el("p",{},"Description fixed by purchasing specification."));return;}
      if(series==="P"&&!current.material_revision_id){
        const manual=field("Component description",current.description);
        host.append(manual.node,button("Save description",()=>save(manual.input.value)));
      }
      if(series==="P") {
        const query=field("Find raw material");
        const results=el("div");
        host.append(query.node,button("Search materials",async()=>{
          try {
            const page=await api.request(`/items?number_series=M&q=${encodeURIComponent(query.input.value)}&limit=100`);
            results.replaceChildren(...page.items.filter(r=>r.lifecycle_state!=="obsolete").map(r=>button(`${r.number} — ${r.description||r.name}`,async()=>{
              try{const selected=await api.request(`/revisions/${r.current_revision_id}/description`);await save(selected.description,r.current_revision_id);}catch(e){error(host,e);}
            })));
            if(!page.items.length)results.append(el("p",{},"No matching materials. Register one in the catalog."));
            if(page.has_more)results.append(el("p",{},"Refine the search to see more materials."));
          }catch(e){error(host,e);}
        }),results,button("Clear material",()=>save("")));
      } else {
        const description=field(series==="A"?"Assembly description":series==="S"?"Purchasing description":"Material description",current.description);
        host.append(description.node,button("Save description",()=>save(description.input.value)));
      }
      host.append(button("Check in",async()=>{try{await api.request(`/revisions/${revision.id}/checkin/fenced`,{method:"POST",body:{expected_checkout_id:checkout.id,expected_checkout_version:checkout.version}});await render(host,item,revision);}catch(e){error(host,e);}}));
    }catch(e){error(host,e);}
  }
  function create(host,navigate) {
    host.classList.add("material-panel");
    const description=field("Material description");
    const locale=el('select',{'aria-label':'Source language'},el('option',{value:'en'},'English'),el('option',{value:'pt-BR'},'Português (Brasil)'));
    locale.value=api.language;
    host.replaceChildren(el("h3",{},"Register raw material"),description.node,el('label',{},'Source language',locale),button("Register material",async()=>{
      const text=description.input.value.trim();
      if(!text){error(host,new Error("Enter a material description."));return;}
      try {
        const item=await api.request("/items",{method:"POST",body:{kind:"part",number_series:"M",name:text.slice(0,200),description:text,source_language:locale.value}});
        navigate(item);
      }catch(e){error(host,e);}
    }));
  }
  return {render,create};
}
