from decimal import Decimal, localcontext
import json
import unittest
from unittest.mock import patch

from harness.tools.qualified_numeric import validate


PROVENANCE = [{"ref": "fixtures/observations.json", "sha256": "0" * 64,
               "selection": "Synthetic observation rows."}]


def encoded(value):
    return json.dumps(value).encode("utf-8")


class SqlGateTests(unittest.TestCase):
    def setUp(self):
        self.source = encoded({
            "schema_version": 1,
            "provenance": PROVENANCE,
            "tables": {"observations": [["station", "text"], ["day", "integer"]]},
            "result_columns": ["station", "history_rows"],
            "scenarios": [
                {"name": name, "bind": {"start": 1, "stop": 3}, "rows": {"observations": rows},
                 "expected": expected}
                for name, rows, expected in (
                    ("exclusive-end", [["A", 1], ["A", 3], ["B", 2]], [["A", 1], ["B", 1]]),
                    ("multiple", [["A", 1], ["A", 2], ["B", 5]], [["A", 2]]),
                    ("ordered", [["B", 2], ["A", 2]], [["A", 1], ["B", 1]]),
                    ("prior", [["A", 0], ["A", 1]], [["A", 1]]),
                )
            ],
        })
        self.good = (b"SELECT station, count(*) AS history_rows FROM observations "
                     b"WHERE day >= :start AND day < :stop GROUP BY station ORDER BY station")
        self.bad = self.good.replace(b"< :stop", b"<= :stop")

    def test_project_select_and_exclusive_end_regression(self):
        result = validate("code-sql", self.source, self.good)
        self.assertEqual(result["scenarios"], 4)
        self.assertEqual(result["result_rows"], 6)
        with self.assertRaisesRegex(ValueError, "exclusive-end.*ordered values"):
            validate("code-sql", self.source, self.bad)

    def test_statement_and_authorizer_boundaries(self):
        candidates = [
            self.good + b" SELECT 1 FROM observations",
            self.good.replace(b"FROM observations", b"FROM sqlite_schema"),
            self.good.replace(b"FROM observations", b"FROM observations()"),
            self.good.replace(b"count(*) AS history_rows", b"load_extension('unused') AS history_rows"),
            self.good.replace(b"count(*) AS history_rows", b"(SELECT 1) AS history_rows"),
        ]
        for candidate in candidates:
            with self.subTest(candidate=candidate[:70]), self.assertRaises(ValueError):
                validate("code-sql", self.source, candidate)

    def test_column_names_and_result_value_types_are_exact(self):
        alias_changed = self.good.replace(b"count(*) AS history_rows", b"count(*) AS n")
        with self.assertRaisesRegex(ValueError, "result columns differ"):
            validate("code-sql", self.source, alias_changed)
        float_count = self.good.replace(b"count(*) AS history_rows", b"1.0 * count(*) AS history_rows")
        with self.assertRaisesRegex(ValueError, "ordered values"):
            validate("code-sql", self.source, float_count)

    def test_runtime_budget_interrupts_large_join(self):
        source = json.loads(self.source)
        source["tables"] = {"facts": [["amount", "integer"]]}
        source["result_columns"] = ["total_amount"]
        rows = [[1]] * 30
        scenarios = source["scenarios"][:2]
        for scenario in scenarios:
            scenario.update(bind={}, rows={"facts": rows}, expected=[[27_000]])
        source["scenarios"] = scenarios
        query = b"SELECT SUM(a.amount) AS total_amount FROM facts a CROSS JOIN facts b CROSS JOIN facts c"
        self.assertEqual(validate("code-sql", encoded(source), query)["result_rows"], 2)
        with patch("harness.tools.qualified_numeric.MAX_QUERY_STEPS", 1_000):
            with self.assertRaisesRegex(ValueError, "execution budget"):
                validate("code-sql", encoded(source), query)

    def test_typed_fixture_rejects_sqlite_input_coercion(self):
        source = json.loads(self.source)
        source["scenarios"][0]["rows"]["observations"][0][-1] = "1"
        with self.assertRaisesRegex(ValueError, "cell type disagrees"):
            validate("code-sql", encoded(source), self.good)


class ReconciliationGateTests(unittest.TestCase):
    def setUp(self):
        measure = {"schema_version": 1, "group_columns": ["station", "month"],
                   "measure": "precipitation", "unit": "mm"}
        self.source = encoded({
            **measure, "provenance": PROVENANCE, "scale": 8,
            "rows": [
                {"row_id": "a", "key": ["A", "2025-01"], "amount": "1.00000001"},
                {"row_id": "b", "key": ["A", "2025-01"], "amount": "2.10000001"},
                {"row_id": "c", "key": ["B", "2025-01"], "amount": "4.12500000"},
            ],
        })
        groups = [
            {"key": ["A", "2025-01"], "count": 2, "total": "3.10000002"},
            {"key": ["B", "2025-01"], "count": 1, "total": "4.12500000"},
        ]
        self.good = encoded({**measure, "groups": groups})
        groups[0]["total"] = "3.1"
        self.bad = encoded({**measure, "groups": groups})

    def test_synthetic_observations_detect_rounding(self):
        self.assertEqual(validate("data-reconciliation", self.source, self.good),
                         {"source_rows": 3, "groups": 2, "scale": 8})
        with self.assertRaisesRegex(ValueError, "exact source recomputation"):
            validate("data-reconciliation", self.source, self.bad)

    def test_group_counts_keys_measure_and_units_are_checked(self):
        for field, value in (("count", True), ("count", 31), ("key", ["C", "2025-01"])):
            candidate = json.loads(self.good)
            candidate["groups"][0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate("data-reconciliation", self.source, encoded(candidate))
        candidate = json.loads(self.good)
        candidate["groups"].pop()
        with self.assertRaisesRegex(ValueError, "omits"):
            validate("data-reconciliation", self.source, encoded(candidate))
        for field, value in (("unit", "cm"), ("measure", "temperature")):
            candidate = json.loads(self.good)
            candidate[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "measure or unit"):
                validate("data-reconciliation", self.source, encoded(candidate))

    def test_exact_cancellation_over_decimal_context_precision(self):
        source, candidate = json.loads(self.source), json.loads(self.good)
        source["scale"] = 18
        source["rows"] = [
            {"row_id": "a", "key": ["X", "2026-01"], "amount": "999999999999999999999999999999.000000000000000001"},
            {"row_id": "b", "key": ["X", "2026-01"], "amount": "-999999999999999999999999999999.000000000000000000"},
        ]
        group = {"key": ["X", "2026-01"], "count": 2, "total": "0.000000000000000001"}
        candidate["groups"] = [group]
        self.assertEqual(validate("data-reconciliation", encoded(source), encoded(candidate))["groups"], 1)
        group["total"] = "0"
        with self.assertRaisesRegex(ValueError, "exact source recomputation"):
            validate("data-reconciliation", encoded(source), encoded(candidate))

    def test_group_total_can_have_more_integer_digits_than_each_amount(self):
        source, candidate = json.loads(self.source), json.loads(self.good)
        source["group_columns"] = candidate["group_columns"] = ["symbol"]
        for count, scale, sign, digits in ((2, 0, "", 45), (5_000, 0, "", 48), (4_000, 18, "-", 48)):
            magnitude = "9" * 44
            if scale:
                magnitude += "." + "9" * scale
            amount = sign + magnitude
            with localcontext() as context:
                context.prec = 80
                exact_total = format(Decimal(amount) * count, "f")
            self.assertEqual(len(exact_total.lstrip("-").split(".")[0]), digits)
            source["scale"] = scale
            source["rows"] = [{"row_id": str(index), "key": ["X"], "amount": amount} for index in range(count)]
            candidate["groups"] = [{"key": ["X"], "count": count, "total": exact_total}]
            pinned = json.dumps(source, separators=(",", ":")).encode("utf-8")
            with self.subTest(count=count, scale=scale):
                self.assertEqual(validate("data-reconciliation", pinned, encoded(candidate))["source_rows"], count)
                candidate["groups"][0]["total"] = exact_total[:-1] + str((int(exact_total[-1]) + 1) % 10)
                with self.assertRaisesRegex(ValueError, "exact source recomputation"):
                    validate("data-reconciliation", pinned, encoded(candidate))

        source["rows"] = [{"row_id": "oversized", "key": ["X"], "amount": "9" * 45}]
        with self.assertRaisesRegex(ValueError, "bounded plain decimal"):
            validate("data-reconciliation", encoded(source), encoded(candidate))

    def test_rejects_ambiguous_decimal_json_and_duplicate_source_ids(self):
        source, candidate = json.loads(self.source), json.loads(self.good)
        for invalid in ("1e0", "NaN", 1.25, "0.000000001"):
            candidate["groups"][0]["total"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate("data-reconciliation", self.source, encoded(candidate))
        source["rows"][1]["row_id"] = source["rows"][0]["row_id"]
        with self.assertRaisesRegex(ValueError, "duplicate source row ID"):
            validate("data-reconciliation", encoded(source), self.good)
        duplicate_json_key = self.good.replace(b'"schema_version": 1,', b'"schema_version": 1, "schema_version": 1,')
        with self.assertRaisesRegex(ValueError, "object names must be unique"):
            validate("data-reconciliation", self.source, duplicate_json_key)


if __name__ == "__main__":
    unittest.main()
