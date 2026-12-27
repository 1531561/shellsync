const {layer = 1} = __CLI__.args;
if (![1, 2].includes(layer)) throw Error("Invalid copper layer");
for (let i=0; i<40 && !await eda.dmt_Project.getCurrentProjectInfo(); i++)
  await new Promise(resolve => setTimeout(resolve, 250));
// Isolated test PCB only. Coordinates in mil, left of both magnet positions.
const tab = await eda.dmt_EditorControl.openDocument(__CLI__.args.pcb);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 30000))
  throw Error("Test PCB not ready");
const pads = [];
for (const x of [200, 500]) {
  const pad = await eda.pcb_PrimitivePad.create(layer, String(pads.length + 1),
    x, 1000, 0, ["ELLIPSE", 60, 60], "GND", null, 0, 0, 0, false, 0);
  if (!pad) throw Error("Test pad failed");
  pads.push(pad.getState_PrimitiveId());
}
const line = await eda.pcb_PrimitiveLine.create("GND", layer, 200, 1000, 500, 1000, 10, false);
const rect = eda.pcb_MathPolygon.createPolygon(["R", 100, 800, 500, 400, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create("GND", layer, rect, "solid", false,
  "ShellSync_GND", 5, 10, false);
if (!line || !pour || !await eda.pcb_Document.save()) throw Error("Copper fixture failed");
return {PAD:pads, LINE:[line.getState_PrimitiveId()], POUR:[pour.getState_PrimitiveId()]};
