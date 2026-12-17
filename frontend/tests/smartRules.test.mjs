import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildQueryDefinition, createRule, hasNestedGroups, isBlankRule, rulesFromQuery, withField, withOp
} from '../src/utils/smartRules.js';

test('query_json survives the editor round trip', () => {
  const query = { version: 1, group: { op: 'OR', rules: [
    { field: 'tags', op: 'in', value: ['Strom', 'Gas'] },
    { field: 'doc_date', op: 'between', value: { from: '2024-01-01', to: '2024-12-31' } },
    { field: 'correspondent', op: 'is_not_empty' },
    { field: 'is_favorite', op: 'equals', value: true },
    { field: 'title', op: 'contains', value: 'Rechnung' }
  ] } };
  const { matchOp, rules } = rulesFromQuery(query);
  assert.equal(matchOp, 'OR');
  assert.deepEqual(buildQueryDefinition(matchOp, rules), query);
});

test('incomplete rules report which rule is missing a value', () => {
  assert.throws(() => buildQueryDefinition('AND', []), /Mindestens eine Regel/);
  assert.throws(() => buildQueryDefinition('AND', [createRule({ field: 'title', op: 'contains' })]), /Regel 1: Wert fehlt/);
  assert.throws(() => buildQueryDefinition('AND', [createRule({ field: 'tags', op: 'in' })]), /Mindestens ein Wert/);
  assert.throws(() => buildQueryDefinition('AND', [createRule({ field: 'doc_date', op: 'between', from: '2024-01-01' })]),
    /Von\/Bis/);
});

test('changing field or operator resets values to valid defaults', () => {
  const rule = createRule({ field: 'title', op: 'contains', value: 'x' });
  const favorite = withField(rule, 'is_favorite');
  assert.deepEqual([favorite.op, favorite.value], ['equals', 'true']);
  assert.equal(withOp(rule, 'between').op, 'contains');
  assert.equal(withOp(rule, 'is_empty').value, '');
  assert.equal(withField(rule, 'unknown').field, 'title');
});

test('missing or invalid rules fall back to one empty rule; nested groups are detected', () => {
  assert.equal(rulesFromQuery(null).rules.length, 1);
  assert.equal(rulesFromQuery({ version: 2, group: { op: 'OR', rules: [] } }).matchOp, 'AND');
  const nested = { version: 1, group: { op: 'AND', rules: [{ type: 'group', group: { op: 'OR', rules: [] } }] } };
  assert.ok(hasNestedGroups(nested));
  assert.ok(!hasNestedGroups({ version: 1, group: { op: 'AND', rules: [{ field: 'title', op: 'is_empty' }] } }));
});

test('blank rules are recognised so the editor can ignore them', () => {
  assert.equal(isBlankRule(createRule()), true);
  assert.equal(isBlankRule({ ...createRule(), value: ' Strom ' }), false);
  assert.equal(isBlankRule({ field: 'correspondent', op: 'is_empty' }), false);
  assert.equal(isBlankRule({ field: 'tags', op: 'in', values: [] }), true);
  assert.equal(isBlankRule({ field: 'doc_date', op: 'between', from: '2024-01-01', to: '' }), false);
  assert.equal(isBlankRule({ field: 'doc_date', op: 'between', from: '', to: '' }), true);
});
