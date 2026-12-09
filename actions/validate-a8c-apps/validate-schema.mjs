// Checks .github/a8c-apps.json against schemas/a8c-apps.schema.json.
// Usage: node validate-schema.mjs <schema> <file> [<label>]
import { readFileSync } from 'node:fs';
import Ajv2020 from 'ajv/dist/2020.js';

const [schemaFile, file, label = file] = process.argv.slice(2);

// An entry or grant matches one of three shapes. When it matches none, `oneOf` reports every shape's errors, so
// report only those of the shape its kind key picks.
const KINDS = {
	privateDependencies: { release: 'releaseEntry', archive: 'archiveEntry', slugs: 'slugsEntry' },
	privateDependencyGrants: { release: 'releaseGrant', archive: 'archiveGrant', slugs: 'slugsGrant' },
};

const problems = [];
const report = (prefix, errors) => {
	for (const e of errors) {
		const where = prefix + e.instancePath || '(top level)';
		if (e.keyword === 'not') {
			problems.push(`${where}: can't be ${JSON.stringify(e.data)}`);
			continue;
		}
		const extra = e.params?.additionalProperty ?? e.params?.allowedValues?.join(', ') ?? '';
		problems.push(`${where}: ${e.message}${extra ? ` (${JSON.stringify(extra)})` : ''}`);
	}
};

try {
	const schema = JSON.parse(readFileSync(schemaFile, 'utf8'));
	const doc = JSON.parse(readFileSync(file, 'utf8'));
	const ajv = new Ajv2020({ allErrors: true, strict: true, strictTypes: false, verbose: true });
	ajv.addSchema(schema);
	const def = (name) => ajv.getSchema(`${schema.$id}#/$defs/${name}`);
	if (!ajv.validate(schema.$id, doc)) {
		const items = new Set();
		for (const e of ajv.errors) {
			const m = e.instancePath.match(/^\/(privateDependencies|privateDependencyGrants)\/(\d+)(?:\/|$)/);
			const item = m && doc[m[1]][m[2]];
			if (!m || item === null || typeof item !== 'object' || Array.isArray(item)) {
				report('', [e]);
				continue;
			}
			const path = `/${m[1]}/${m[2]}`;
			if (items.has(path)) continue;
			items.add(path);
			const kinds = Object.keys(KINDS[m[1]]).filter((k) => Object.hasOwn(item, k));
			if (kinds.length !== 1) {
				problems.push(`${path}: needs exactly one of ${Object.keys(KINDS[m[1]]).join(', ')}`);
				continue;
			}
			const validate = def(KINDS[m[1]][kinds[0]]);
			if (!validate(item)) report(path, validate.errors);
		}
	}
} catch (err) {
	problems.push(`couldn't check it against the schema: ${err.message}`);
}

// Every line starts with the file's name, so a control character in a key can't start a workflow command.
const clean = (line) => line.replace(/[\x00-\x1f\x7f]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, '0')}`);
for (const p of new Set(problems)) console.log(clean(`${label}: ${p}`));
// Not process.exit(): it can drop output still queued for a pipe.
process.exitCode = problems.length ? 1 : 0;
