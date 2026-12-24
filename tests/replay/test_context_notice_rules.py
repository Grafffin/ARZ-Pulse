import unittest,copy
from radar_v1.rules.context_notices import evaluate
from cases.brief.dependencies import digest
N=1798104600
def seal(x):x["digest"]=digest({k:v for k,v in x.items() if k!="digest"});return x
class Notice(unittest.TestCase):
    def cases(self):
        return {"G01":dict(model="fixture car",availability="announced",how_to_get="fixture:event"),
                "I01":dict(deadline=N+100,responsible_role="fixture admin",application_ref="fixture:application"),
                "K01":dict(prior_date=N-500,new_fact="fixture changed",exact_relation="fixture:old"),
                "K08":dict(prior_date=N-500,changed_fact="fixture correction",exact_correction="fixture:old")}
    def row(self,k,d):
        return seal(dict(mode="synthetic",rule=k,scope="pc:fixture",object_ref="fixture:object",source_ref="fixture:new",date=N-1,previous_ref="fixture:old",details=copy.deepcopy(d)))
    def test_five_scenarios_per_rule(self):
        for k,d in self.cases().items():
            with self.subTest(rule=k):
                row=self.row(k,d)
                self.assertEqual(evaluate(row,now=N)["state"],"research")
                x=copy.deepcopy(row);x["scope"]="";self.assertEqual(evaluate(seal(x),now=N)["state"],"watch")
                x=copy.deepcopy(row);x["date"]=N+1;self.assertEqual(evaluate(seal(x),now=N)["state"],"watch")
                x=copy.deepcopy(row);x["details"].pop(next(iter(d)));self.assertEqual(evaluate(seal(x),now=N)["state"],"watch")
                x=copy.deepcopy(row);x["source_ref"]="fixture:tampered";self.assertEqual(evaluate(x,now=N)["state"],"blocked")
if __name__=="__main__":unittest.main()
