import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from analysis import clean_dataset, summarize


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.imputed = clean_dataset((ROOT / "phase1/All_Diets.csv").read_bytes())

    def test_matches_phase_one_baseline(self):
        result=summarize(self.rows,self.imputed)
        self.assertEqual(result["summary"]["total_recipes"],7806)
        expected={"dash":(1745,69.282275),"keto":(1512,101.266508),"mediterranean":(1753,101.112316),"paleo":(1274,88.674765),"vegan":(1522,56.157030)}
        for row in result["charts"]["averages"]:
            count,protein=expected[row["diet"]]
            self.assertEqual(row["count"],count);self.assertAlmostEqual(row["protein"],protein,places=5)
        self.assertEqual(len(result["charts"]["top_protein"]),25)
        json.dumps(result,allow_nan=False)

    def test_filters_apply_to_charts_and_table(self):
        result=summarize(self.rows,self.imputed,"vegan","chili",2,3)
        self.assertTrue(all(r["diet"]=="vegan" and "chili" in (r["name"]+r["cuisine"]).lower() for r in result["recipes"]))
        self.assertEqual(len(result["charts"]["averages"]),1)
        self.assertEqual(sum(r["count"] for r in result["charts"]["distribution"]),result["pagination"]["total"])
        self.assertEqual(result["pagination"]["page"],2)

    def test_empty_results_and_page_bounds(self):
        result=summarize(self.rows,self.imputed,search="__nonexistent__",page=999)
        self.assertEqual(result["recipes"],[]);self.assertEqual(result["charts"]["averages"],[])
        self.assertEqual(result["pagination"]["page"],1)
        with self.assertRaises(ValueError):summarize(self.rows,self.imputed,"not-a-diet")

    def test_invalid_values_are_imputed_from_valid_column_means(self):
        raw=b'Diet_type,Recipe_name,Cuisine_type,Protein(g),Carbs(g),Fat(g)\n KETO ,one,Italian,10,20,5\nketo,two,Italian,-2,nan,inf\n'
        rows,missing=clean_dataset(raw)
        self.assertEqual(rows[1]["protein"],10);self.assertEqual(rows[1]["carbs"],20);self.assertEqual(rows[1]["fat"],5)
        self.assertEqual(rows[0]["diet"],"keto");self.assertEqual(sum(missing.values()),3)

    def test_missing_or_unusable_data_rejected(self):
        with self.assertRaises(ValueError):clean_dataset(b'Diet_type\nketo\n')
        with self.assertRaises(ValueError):clean_dataset(b'Diet_type,Recipe_name,Cuisine_type,Protein(g),Carbs(g),Fat(g)\nketo,a,b,nan,1,1\n')


if __name__=="__main__":unittest.main()
