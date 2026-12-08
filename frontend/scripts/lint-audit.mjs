import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const SRC_DIR = join(process.cwd(), 'src');
const ISSUES = [];

const RULES = [
  {
    name: 'no-dangerous-html',
    pattern: /dangerouslySetInnerHTML|\.innerHTML\s*=/,
    message: 'Avoid direct HTML injection sinks (XSS risk).',
  },
  {
    name: 'no-eval',
    pattern: /\beval\s*\(|new\s+Function\s*\(/,
    message: 'Avoid dynamic code evaluation.',
  },
  {
    name: 'no-localstorage-auth-tokens',
    pattern: /(?:localStorage|sessionStorage)\.setItem\([^)]*(?:token|password|secret)/i,
    message: 'Never persist auth tokens or secrets in Web Storage; use in-memory state + HttpOnly cookies.',
  },
];

function walk(dir) {
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) {
      walk(full);
    } else if (/\.(ts|tsx)$/.test(entry) && !full.includes('test')) {
      const content = readFileSync(full, 'utf8');
      const lines = content.split(/\r?\n/);
      lines.forEach((line, idx) => {
        for (const rule of RULES) {
          if (rule.pattern.test(line)) {
            ISSUES.push(`${full}:${idx + 1} [${rule.name}] ${rule.message}`);
          }
        }
      });
    }
  }
}

walk(SRC_DIR);

if (ISSUES.length > 0) {
  console.error('Frontend static lint & security audit failed:\n' + ISSUES.join('\n'));
  process.exit(1);
}

console.log('Frontend static security & quality audit passed cleanly (0 issues).');
