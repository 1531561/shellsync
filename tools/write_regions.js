const {layer = 1} = __CLI__.args;
if (![1, 2].includes(layer)) throw Error("Invalid copper layer");
// Only called for a newly generated test PCB. Never replace existing primitives.
const {pcb, zones} = __CLI__.args;
const tab = await eda.dmt_EditorControl.openDocument(pcb);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 30000))
  throw Error("PCB not ready");
const api = eda.pcb_PrimitiveRegion;
const existing = await api.getAll();
const names = zones.map(z => "ShellSync_M" + z.magnet);
const ids = rows => rows.map(r => r.getState_PrimitiveId()).sort();
if (JSON.stringify(ids(existing)) !== JSON.stringify(__CLI__.args.expectedIds))
  throw Error("Unexpected regions; abort");
if (!existing.length) {
  for (const [i, zone] of zones.entries()) {
    const [x,y,X,Y] = zone.xyxy_mm.map(v => v / 0.0254);
    const polygon = eda.pcb_MathPolygon.createPolygon(["R", x,y,X-x,Y-y,0,0]);
    if (!await api.create(layer, polygon, [2,5], names[i], 10, false))
      throw Error("Region creation failed");
  }
  if (!await eda.pcb_Document.save()) throw Error("Save failed");
}
const result = await api.getAll();
return {ids:ids(result), created:result.length-existing.length, count:result.length,
  regions:result.map(r=>[r.getState_PrimitiveId(),r.getState_Layer(),r.getState_RuleType()])};
