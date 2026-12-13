import { createHash, randomUUID } from "node:crypto";
import ff from "@ghosttypes/ff-api";
import { check, mappings } from "./printer.js";

const rgb = /^#[0-9a-f]{6}$/i;
const fingerprint = (value) =>
  createHash("sha256").update(JSON.stringify(value)).digest("hex");
const invalid = "The printer or spools changed. Refresh and review again.";

export async function files(printer) {
  const h = printer.http;
  const data = await h.postJson("/gcodeList", h.credentials());
  const rows = data?.gcodeListDetail?.length
    ? data.gcodeListDetail
    : (data?.gcodeList ?? data?.gcodeListDetail);
  check(
    Number(data?.code) === 0 && Array.isArray(rows),
    "AD5X could not list stored files.",
  );
  return rows.slice(0, 500).flatMap((row) => {
    const name = typeof row === "string" ? row : row?.gcodeFileName;
    if (
      typeof name !== "string" ||
      /[\/\\\x00-\x1f]/.test(name) ||
      !/\.(gcode|gx|g|gco|3mf)$/i.test(name)
    )
      return [];
    const tools = (row.gcodeToolDatas || [])
      .map((t) => ({
        index: Number(t.toolId),
        material: String(t.materialName || "").trim(),
        color: String(t.materialColor || "").toUpperCase(),
      }))
      .sort((a, b) => a.index - b.index);
    const count = Number(row.gcodeToolCnt ?? tools.length);
    const legacy = !tools.length && !count && !Number(row.useMatlStation);
    const incomplete =
      !legacy &&
      (!tools.length ||
        tools.length !== count ||
        count > 4 ||
        tools.some(
          (t, i) =>
            !Number.isInteger(t.index) ||
            t.index < 0 ||
            t.index > 3 ||
            (i > 0 && t.index === tools[i - 1].index) ||
            !t.material ||
            !rgb.test(t.color),
        ));
    return [
      {
        name,
        seconds: Number(row.printingTime) || 0,
        grams: Number(row.totalFilamentWeight) || 0,
        tools,
        count,
        legacy,
        blocked: incomplete
          ? "Missing or unsupported tool data. Review on the AD5X."
          : "",
        key: fingerprint(row),
      },
    ];
  });
}

// A review belongs to one authenticated phone, printer, operation and slot snapshot.
// Consume it before any I/O, including on uncertainty. A restart forgets all tickets.
export function station(getPrinter) {
  const reviews = new Map();
  const signature = (p, s) =>
    fingerprint([p.serial, p.host, s.slots, s.changing]);
  return {
    async review(kind, owner) {
      const p = getPrinter();
      const items = kind === "stored" ? await files(p) : undefined;
      const status = await p.read();
      const ticket = randomUUID(),
        now = Date.now();
      for (const [k, r] of reviews) if (r.until < now) reviews.delete(k);
      if (reviews.size >= 128) reviews.delete(reviews.keys().next().value);
      reviews.set(ticket, {
        owner,
        kind,
        signature: signature(p, status),
        until: now + 300000,
        keys: items?.map((f) => f.key),
      });
      return {
        ticket,
        items,
        slots: status.slots,
        materials: ff.AD5X_MATERIALS,
        palette: ff.AD5X_PALETTE,
      };
    },
    async execute(kind, data, owner) {
      const review = reviews.get(data.ticket);
      check(
        review &&
          review.owner === owner &&
          review.kind === kind &&
          review.until > Date.now(),
        "Review expired or already submitted. Check the AD5X before trying again.",
      );
      reviews.delete(data.ticket);
      const p = getPrinter();
      let job;
      if (kind === "stored") {
        const list = await files(p);
        job = list.find((f) => f.key === data.key);
        check(
          job &&
            !job.blocked &&
            review.keys.includes(data.key) &&
            list.filter((f) => f.name === job.name).length === 1,
          "Stored file changed or ambiguous. Refresh the list.",
        );
      }
      const s = await p.read();
      check(
        getPrinter() === p && signature(p, s) === review.signature,
        invalid,
      );
      check(
        s.state === "Ready" && !s.error && !s.changing,
        "Wait for the printer and IFS to be ready.",
      );
      const uncertain =
        "Command unconfirmed. Check the AD5X before trying again.";
      if (job) {
        check(
          typeof data.leveling === "boolean" && data.clearPlate === true,
          "Check the bed and leveling first.",
        );
        check(
          Array.isArray(data.slots) && data.slots.length === job.tools.length,
          "Check tool assignments.",
        );
        if (job.legacy)
          check(
            data.direct === true,
            "Confirm single-material printing with the currently loaded filament.",
          );
        const materialMappings = job.legacy
          ? []
          : mappings(
              job.tools.map((t, i) => ({ ...t, slot: data.slots[i] })),
              s.slots,
            );
        // Stored G-code can use a sparse subset of the four tool numbers.
        materialMappings.forEach((mapping, i) => {
          mapping.toolId = job.tools[i].index;
        });
        ff.validateMaterialMappings(materialMappings);
        check(
          await p.device.startLocalJob({
            fileName: job.name,
            levelingBeforePrint: data.leveling,
            timeLapseVideo: data.record === true,
            materialMappings,
          }),
          uncertain,
        );
      } else {
        const slot = s.slots.find((x) => x.id === data.slot);
        check(
          slot &&
            Number.isInteger(data.slot) &&
            data.slot >= 1 &&
            data.slot <= 4,
          "Invalid IFS slot.",
        );
        if (data.action === "configure") {
          check(
            ff.AD5X_MATERIALS.includes(data.material) &&
              ff.AD5X_PALETTE.some((x) => x.hex === data.color),
            "Choose a supported material and palette color.",
          );
          check(
            await p.device.configureSlot(slot.id, data.material, data.color),
            uncertain,
          );
        } else {
          check(
            ["load", "unload"].includes(data.action),
            "Invalid filament action.",
          );
          check(
            slot.present &&
              (data.action === "unload" ? slot.active : !slot.active),
            "Check the inserted spool and active slot on the AD5X.",
          );
          check(
            await p.device.slotAction(
              slot.id,
              data.action === "load"
                ? ff.SlotAction.Load
                : ff.SlotAction.Unload,
            ),
            uncertain,
          );
        }
      }
      return { accepted: true, fileName: job?.name };
    },
  };
}
