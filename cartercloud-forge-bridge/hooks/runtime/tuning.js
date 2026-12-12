import { check } from "./printer.js";
export function overrides(o) {
  const out = {};
  const pick = (k, allowed) => {
    check(allowed.includes(o[k]), "Invalid " + k + " option.");
    return o[k];
  };
  if (o.infill != null)
    out.sparse_infill_density =
      pick("infill", [0, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100]) + "%";
  if (o.walls != null)
    out.wall_loops = String(pick("walls", [1, 2, 3, 4, 5, 6]));
  if (o.support != null) {
    out.enable_support =
      pick("support", ["off", "normal", "tree"]) === "off" ? "0" : "1";
    if (o.support !== "off") out.support_type = o.support + "(auto)";
  }
  if (o.brim != null) {
    out.brim_type = pick("brim", [false, true]) ? "outer_only" : "no_brim";
    out.brim_width = o.brim ? "5" : "0";
  }
  if (o.texture != null) {
    const kind = pick("texture", ["off", "fine", "coarse"]);
    out.fuzzy_skin = kind === "off" ? "none" : "external";
    if (kind !== "off") {
      out.fuzzy_skin_thickness = kind === "fine" ? "0.1" : "0.25";
      out.fuzzy_skin_point_distance = kind === "fine" ? "0.4" : "0.8";
    }
  }
  return out;
}
export function inspect(bytes, expected) {
  const actual = {},
    text = bytes.toString("utf8");
  for (const [key, want] of Object.entries(expected)) {
    const value = text
      .match(new RegExp("^;\\s*" + key + "\\s*=\\s*([^\\r\\n]+)", "m"))?.[1]
      ?.trim();
    actual[key] = value || "unreported";
    if (value !== String(want) && !(value && Number(value) === Number(want)))
      return {
        actual,
        problem:
          "Check " +
          key.replaceAll("_", " ") +
          ". The slice did not confirm your selection.",
      };
  }
  return { actual };
}
