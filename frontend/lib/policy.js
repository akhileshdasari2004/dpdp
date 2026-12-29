export const ACTION_RANK = { allow: 0, mask: 1, block: 2 };

// Reads only simple block-style YAML. Returns null for anything it cannot edit without guessing.
export function readPolicyText(text) {
  const lines = text.split("\n");
  const model = { lines: lines, entities: {}, scores: {}, entityLine: {}, scoreLine: {}, scoreHeader: -1, scoreIndent: "  ", defaultAction: null, defaultLine: -1, minScore: null };
  let block = null;
  const seen = {};
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (/^\s*(#.*)?$/.test(line)) continue;
    if (!/^\s/.test(line)) {
      const key = line.split(":")[0];
      if (seen[key]) return null;
      seen[key] = true;
      block = null;
      if (/^entities:\s*(#.*)?$/.test(line)) block = "entities";
      else if (/^entity_min_scores:\s*(#.*)?$/.test(line)) { block = "scores"; model.scoreHeader = i; }
      else if (key === "entities" || key === "entity_min_scores" || /[&*{<]/.test(line.split("#")[0])) return null;
      const action = line.match(/^default_action:\s*(allow|mask|block)\s*(#.*)?$/);
      if (action) { model.defaultAction = action[1]; model.defaultLine = i; }
      const min = line.match(/^min_score:\s*([0-9.]+)\s*(#.*)?$/);
      if (min) model.minScore = Number(min[1]);
      continue;
    }
    if (!block) continue;
    const item = block === "entities"
      ? line.match(/^(\s+)([A-Z0-9_]+):\s*(allow|mask|block)\s*(#.*)?$/)
      : line.match(/^(\s+)([A-Z0-9_]+):\s*([0-9]*\.?[0-9]+)\s*(#.*)?$/);
    if (!item) return null;
    if (block === "entities") {
      if (item[2] in model.entities) return null;
      model.entities[item[2]] = item[3];
      model.entityLine[item[2]] = i;
    } else {
      if (item[2] in model.scores) return null;
      model.scores[item[2]] = Number(item[3]);
      model.scoreLine[item[2]] = i;
      model.scoreIndent = item[1];
    }
  }
  return model;
}

export function sameMap(a, b) {
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((k) => a[k] === b[k]);
}

export function writeAction(model, type, action) {
  const lines = model.lines.slice();
  const i = model.entityLine[type];
  lines[i] = lines[i].replace(/(:\s*)(allow|mask|block)/, "$1" + action);
  return lines.join("\n");
}

export function writeScore(model, type, value) {
  const lines = model.lines.slice();
  const i = model.scoreLine[type];
  if (i !== undefined) {
    if (value === null) {
      lines.splice(i, 1);
      if (Object.keys(model.scores).length === 1) lines.splice(model.scoreHeader, 1);
    } else {
      lines[i] = lines[i].replace(/(:\s*)[0-9]*\.?[0-9]+/, "$1" + value);
    }
  } else if (value !== null) {
    if (model.scoreHeader >= 0) lines.splice(model.scoreHeader + 1, 0, model.scoreIndent + type + ": " + value);
    else lines.push("entity_min_scores:", "  " + type + ": " + value);
  }
  return lines.join("\n");
}
