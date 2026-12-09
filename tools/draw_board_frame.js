// 由真源驱动，在一个已创建/打开的工程里创建 PCB 并绘制板框
// 用法：先 createProject 得到 uuid，openProject 打开，再调本脚本
// __CLI__.args: { projectUuid, w, h, name }
const args = __CLI__.args || {};
const out = { steps: [] };
const log = (k, v) => out.steps.push([k, v]);
try {
  const mm = 1000 / 25.4;
  const W = args.w || 36, H = args.h || 72;
  const uuid = args.projectUuid;
  if (!uuid) throw new Error('projectUuid required');

  await eda.dmt_Project.openProject(uuid);
  await eda.dmt_Project.waitForReady(uuid, 30000);
  log('opened', true);

  const pcbUuid = await eda.dmt_Pcb.createPcb();
  log('pcbUuid', pcbUuid);
  if (!pcbUuid) throw new Error('createPcb returned undefined');
  await eda.dmt_Project.waitForReady(uuid, 30000);
  await new Promise(r => setTimeout(r, 800));

  const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  log('tabId', tabId);
  const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId || pcbUuid, 30000);
  log('ready', ready);
  if (!ready) throw new Error('document not ready');

  // 坐标 mm→mil；板框层 11；矩形板框
  const poly = eda.pcb_MathPolygon.createPolygon(['R', 0, 0, W * mm, H * mm, 0, 0]);
  if (!poly) throw new Error('createPolygon returned undefined');
  const frame = await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, false);
  log('frameCreated', !!frame);
  if (frame) {
    log('frameSrc', JSON.stringify(frame.getState_Polygon().getSource()));
    log('frameLayer', frame.getState_Layer());
  }

  const saved = await eda.pcb_Document.save();
  log('saved', saved);
  out.projectUuid = uuid;
  out.pcbUuid = pcbUuid;
  out.frameSizeMM = [W, H];
} catch (e) {
  out.error = String(e && e.stack || e);
}
return out;
