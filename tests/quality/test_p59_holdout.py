"""Fresh synthetic counterexample set not used in paired P39 fixture."""
import runpy,time,statistics,tracemalloc,json,unittest
from radar_v1.compare import compare_fixture
f=runpy.run_path("tests/replay/test_radar_comparison.py");N=f["N"];row=f["row"]
def fresh():
    text="После патча ошибка сервера, сбой обновления и краш"
    rows=[row(10,"Лаг", "red","quiet1"),row(11,"Краш","blue","quiet2"),row(12,text,"red","r"),
          row(13,text,"blue","b"),row(14,text,"mobile","m"),row(15,text,"red","r"),row(16,"Новый ивент начался сегодня вечером", "red","event")]
    links=[dict(left=["fixture:source12","1",1],right=["fixture:source15","1",1],kind="native_link",object_id=None,verified=True)]
    return rows,links
def measure():
    rows,links=fresh();metrics={}
    for mode in ("legacy","local_shadow"):
        durations=[]
        for _ in range(30):
            start=time.perf_counter_ns();result=compare_fixture(rows,links,now=N,mode=mode);durations.append((time.perf_counter_ns()-start)/1e6)
        tracemalloc.start();compare_fixture(rows,links,now=N,mode=mode);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        metrics[mode]=dict(result=result,p50_ms=round(statistics.median(durations),3),p95_ms=round(sorted(durations)[28],3),python_peak_bytes=peak,samples=30)
    return dict(synthetic=True,metrics=metrics,not_live_performance=True)
class Holdout(unittest.TestCase):
    def test_new_slice(self):
        rows,links=fresh();x=compare_fixture(rows,links,now=N,mode="local_shadow")
        self.assertEqual((x["candidate"]["missed"],x["candidate"]["false_merges"]),(0,0))
        self.assertGreater(x["legacy"]["missed"],0);self.assertGreater(x["legacy"]["false_merges"],0)
if __name__=="__main__":unittest.main()
