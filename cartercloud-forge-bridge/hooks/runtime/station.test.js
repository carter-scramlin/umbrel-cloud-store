import test from "node:test";
import assert from "node:assert/strict";
import { station } from "./station.js";
import { Camera } from "./camera.js";
import { Printer } from "./printer.js";
import { createServer } from "node:http";
import { once } from "node:events";

test("camera tries snapshot when MJPEG fails, then backs off when both fail", async () => {
  let calls = 0;
  const camera = new Camera("local", async (url) => {
    calls++;
    if (calls === 2 && url.endsWith("snapshot"))
      return { ok: true, body: [Buffer.from([255, 216, 9, 255, 217])] };
    throw Error();
  });
  assert.equal((await camera.frame()).length, 5);
  await new Promise((resolve) => setImmediate(resolve));
  camera.updated = 0;
  await assert.rejects(camera.frame(), /No frames/);
  await assert.rejects(camera.frame(), /Retrying/);
  assert.equal(calls, 4);
  clearTimeout(camera.idle);
});
test("AD5X protocol for saved files and IFS, confirmation replay and state changes", async (t) => {
  let commands = [],
    color = "#F72224",
    filename = "red.gcode";
  const server = createServer(async (req, res) => {
    let text = "";
    for await (const chunk of req) text += chunk;
    const row = JSON.parse(text);
    const detail = {
      pid: "0026",
      status: "ready",
      matlStationInfo: {
        currentSlot: 1,
        slotCnt: 4,
        stateAction: 0,
        slotInfos: [1, 2].map((slotId) => ({
          slotId,
          hasFilament: 1,
          materialName: "PLA",
          materialColor: color,
        })),
      },
    };
    const file = {
      gcodeFileName: filename,
      gcodeToolCnt: 2,
      gcodeToolDatas: [
        { toolId: 3, materialName: "PLA", materialColor: "#067749" },
        { toolId: 0, materialName: "PLA", materialColor: "#F72224" },
      ],
    };
    if (["/control", "/printGcode"].includes(req.url)) commands.push(row);
    res.end(
      JSON.stringify({
        code: 0,
        message: "Success",
        detail,
        gcodeListDetail: [file],
      }),
    );
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => {
    server.closeAllConnections();
    server.close();
  });
  const p = new Printer("test", "abc", "127.0.0.1", server.address().port);
  const api = station(() => p);
  const prepare = async () => {
    const { ticket, items } = await api.review("stored", "a");
    return {
      ticket,
      key: items[0].key,
      slots: [2, 1],
      leveling: true,
      clearPlate: true,
      record: true,
    };
  };
  let data = await prepare();
  await assert.rejects(api.execute("stored", data, "b"));
  await api.execute("stored", data, "a");
  await assert.rejects(api.execute("stored", data, "a"));
  assert.equal(commands[0].fileName, filename);
  assert.equal(commands[0].timeLapseVideo, true);
  assert.equal(commands[0].materialMappings[0].slotId, 2);
  assert.deepEqual(
    commands[0].materialMappings.map((t) => t.toolId),
    [0, 3],
  );
  data = await prepare();
  color = "#067749";
  await assert.rejects(api.execute("stored", data, "a"), /changed/);
  data = await prepare();
  filename = "new.gcode";
  await assert.rejects(api.execute("stored", data, "a"), /changed/);
  const act = async (action, slot, material = "PLA") =>
    api.execute(
      "filament",
      {
        ticket: (await api.review("filament", "a")).ticket,
        slot,
        action,
        material,
        color,
      },
      "a",
    );
  await assert.rejects(act("configure", 2, "bogus"));
  await act("configure", 2, "PETG");
  await act("load", 2);
  await act("unload", 1);
  assert.equal(commands.length, 4);
  assert.equal(commands[1].payload.args.mt, "PETG");
  assert.equal(commands[1].payload.args.rgb, color);
  assert.deepEqual(
    commands.slice(2).map((x) => x.payload.args.action),
    [0, 1],
  );
});
