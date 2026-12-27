const {layer = 1} = __CLI__.args;
if (![1, 2].includes(layer)) throw Error("Invalid copper layer");
const {pcb, changes, ids} = __CLI__.args;
for (let i=0; i<40 && !await eda.dmt_Project.getCurrentProjectInfo(); i++)
  await new Promise(resolve => setTimeout(resolve, 250));
const tab = await eda.dmt_EditorControl.openDocument(pcb);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 8000))
  throw Error("PCB not ready");
const api = eda.pcb_PrimitiveRegion;
const rows = await api.getAll();
const keys = list => list.map(r => r.getState_PrimitiveId()).sort();
if (JSON.stringify(keys(rows)) !== JSON.stringify(ids) ||
    changes.some(c => !ids.includes(c.id)) ||
    rows.some(r => r.getState_PrimitiveLock() || r.getState_Layer() !== layer ||
      r.getState_RuleType().slice().sort().join() !== "2,5"))
  throw Error("Region state changed");
for (const {id, box} of changes) {
  const [x,y,X,Y] = box.map(v => v / 0.0254);
  const complexPolygon = eda.pcb_MathPolygon.createPolygon(["R", x,y,X-x,Y-y,0,0]);
  if (!complexPolygon || !await api.modify(id, {complexPolygon}))
    throw Error("Modify failed");
}
if (changes.length && !await eda.pcb_Document.save()) throw Error("Save failed");
return {ids:keys(await api.getAll()), updated:changes.length};
