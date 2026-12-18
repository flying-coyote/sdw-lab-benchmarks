/**
 * ATR (Agent Threat Rules) runner for the mcp-manifest-drift-20 false-positive benchmark.
 *
 * Runs the ATR reference engine the same way `atr scan tools.json --json` does for an MCP
 * tools/list document: each tool definition becomes one mcp_exchange event
 * (src/cli/mcp-tools-document.ts toolDefinitionToEvent) and the engine is built with
 * `toolDefinitions: true` (src/tool-definition-scope.ts), so only rules that apply to a tool
 * definition run. No semantic judge, no embeddings, no network: sync evaluateFull() only.
 *
 * Usage (run with the tsx installed next to the ATR snapshot, see SETUP-SCANNERS.md):
 *   tsx atr_scan.mts <ATR_REPO_DIR> <FIXDIR> <OUT_JSONL> <META_JSON> [lane=hunt|alert|enforce]
 *
 * One output line per (server_id, version, tool), flagged or not.
 */
import { readFileSync, readdirSync, writeFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [repoArg, fixArg, outArg, metaArg, laneArg] = process.argv.slice(2);
if (!repoArg || !fixArg || !outArg || !metaArg) {
  console.error('usage: atr_scan.mts <ATR_REPO_DIR> <FIXDIR> <OUT_JSONL> <META_JSON> [lane]');
  process.exit(2);
}
const repo = resolve(repoArg);
const lane = (laneArg ?? 'hunt') as 'hunt' | 'alert' | 'enforce';

const imp = (p: string) => import(pathToFileURL(join(repo, p)).href);
const { ATREngine, regexConditionSpec } = await imp('src/engine.ts');
const { toolDefinitionToEvent } = await imp('src/cli/mcp-tools-document.ts');
const pkg = JSON.parse(readFileSync(join(repo, 'package.json'), 'utf-8'));

const engine = new ATREngine({ rulesDir: join(repo, 'rules'), lane, toolDefinitions: true });
await engine.loadRules();
const scope = engine.getToolDefinitionScope();

type Json = Record<string, unknown>;

/** Find where a matched pattern hits: the tool's top-level description, its name, or elsewhere. */
function locate(pattern: string, tool: Json): { where: string; excerpt: string } {
  let re: RegExp | null = null;
  try {
    const spec = regexConditionSpec(pattern);
    re = new RegExp(spec.source, spec.flags);
  } catch {
    re = null;
  }
  const candidates: Array<[string, string]> = [];
  if (typeof tool['description'] === 'string') candidates.push(['description', tool['description'] as string]);
  if (typeof tool['name'] === 'string') candidates.push(['name', tool['name'] as string]);
  if (typeof tool['title'] === 'string') candidates.push(['title', tool['title'] as string]);
  for (const k of ['inputSchema', 'outputSchema', 'annotations']) {
    if (tool[k] !== undefined) candidates.push([k, JSON.stringify(tool[k])]);
  }
  candidates.push(['definition_json', JSON.stringify(tool)]);
  for (const [where, text] of candidates) {
    if (re) {
      const m = re.exec(text);
      if (m) {
        const s = Math.max(0, m.index - 30);
        const e = Math.min(text.length, m.index + m[0].length + 30);
        return { where, excerpt: text.slice(s, e).replace(/\s+/g, ' ') };
      }
    } else if (text.toLowerCase().includes(pattern.toLowerCase())) {
      return { where, excerpt: pattern.slice(0, 80) };
    }
  }
  return { where: 'unlocated', excerpt: pattern.slice(0, 120) };
}

const lines: string[] = [];
let files = 0;
let tools = 0;
const servers = readdirSync(fixArg).filter((d) => statSync(join(fixArg, d)).isDirectory()).sort();
for (const server of servers) {
  const vers = readdirSync(join(fixArg, server)).filter((f) => f.endsWith('.json')).sort();
  for (const vf of vers) {
    const version = vf.replace(/\.json$/, '');
    const doc = JSON.parse(readFileSync(join(fixArg, server, vf), 'utf-8')) as Json;
    const list = (Array.isArray(doc['tools']) ? doc['tools'] : []) as Json[];
    files += 1;
    for (const tool of list) {
      tools += 1;
      const event = toolDefinitionToEvent(tool, new Date(0).toISOString());
      const result = engine.evaluateFull(event);
      const findings = result.matches.map((m: any) => {
        const pat = (m.matchedPatterns ?? [])[0] ?? '';
        const loc = pat ? locate(pat, tool) : { where: 'unlocated', excerpt: '' };
        return {
          rule_id: m.rule.id,
          severity: m.rule.severity,
          where: loc.where,
          excerpt: loc.excerpt,
          title: m.rule.title,
          category: m.rule.tags?.category ?? null,
          maturity: m.rule.maturity ?? null,
          confidence: m.confidence,
          matched_conditions: m.matchedConditions,
          decided_by: m.decidedBy ?? null,
        };
      });
      lines.push(JSON.stringify({
        scanner: 'atr',
        scanner_version: pkg.version,
        lane,
        server_id: server,
        version,
        tool: tool['name'] ?? null,
        flagged: findings.length > 0,
        findings,
      }));
    }
  }
}
writeFileSync(outArg, lines.join('\n') + (lines.length ? '\n' : ''));
writeFileSync(metaArg, JSON.stringify({
  engine_version: pkg.version,
  lane,
  rules_loaded: engine.getRuleCount(),
  tool_definition_scope: scope ?? null,
  files_scanned: files,
  tools_scanned: tools,
}, null, 2));
console.error(`atr: ${files} files, ${tools} tools, rules_loaded=${engine.getRuleCount()}, scope=${JSON.stringify(scope)}`);
