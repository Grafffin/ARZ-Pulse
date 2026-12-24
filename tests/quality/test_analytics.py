import unittest
from quality.analytics import report
from editorial_ui.analytics import analytics_html
class Analytics(unittest.TestCase):
    def test_zero_denominator_unknown(self):
        x=report([],mode="synthetic",cohort="fixture")
        self.assertIsNone(x["draft_ratio"]);self.assertIn("не определено",analytics_html(x))
        self.assertIn("Синтетическая выборка",analytics_html(x))
    def test_no_historical_relabel(self):
        with self.assertRaises(ValueError):report([],mode="historical_aggregate",cohort="historical")
    def test_funnel(self):
        x=report([dict(event_id="fixture:1",detected=True,evidence=True,draft=True),dict(event_id="fixture:2",detected=True,evidence=False,draft=False,first_loss="body_unread")],mode="synthetic",cohort="fixture")
        self.assertEqual((x["detected_ratio"],x["evidence_ratio"],x["draft_ratio"]),(1,.5,1))
        self.assertEqual(x["first_losses"],{"body_unread":1})
if __name__=="__main__":unittest.main()
