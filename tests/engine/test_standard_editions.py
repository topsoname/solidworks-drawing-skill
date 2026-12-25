from copy import deepcopy
from datetime import date
import unittest
from drawing_triage import build
import review_plan
from standard_editions import SNAPSHOT, _ENTRIES, _REPLACED, references, resolve, review, alerts


class EditionScreen(unittest.TestCase):
    def test_fasteners_in_legacy_assembly_schedules(self):
        rows=review(dict(standard_checks=['螺钉 GB/T 65-2000 M5×50',
            'GB/T 68-1985','GB/T 75-1985','GB/T 75-2026','GB/T 868 3×12',
            'GB/T 1099-1979','GB/T 1098-1979','GB 868-1976']))
        self.assertEqual([q['status'] for q in rows],['superseded']*3+
            ['pending','undated','unknown','superseded','superseded'])
        self.assertEqual([q['records'][0]['edition'] for q in rows[:3]],
            ['GB/T 65-2016','GB/T 68-2016','GB/T 75-2018'])
        self.assertEqual(rows[2]['related'][0]['effective'],'2027-03-01')
        self.assertEqual(rows[3]['related'][0]['relation'],'applicable_in_snapshot')
        self.assertEqual(rows[4]['records'][0]['edition'],'GB/T 868-1986')
        self.assertEqual(rows[5]['records'],[])
        self.assertEqual(rows[5]['related'][0]['edition'],'GB/T 1099.1-2003')
        self.assertEqual(rows[6]['records'][0]['edition'],'GB/T 1098-2003')
        self.assertEqual(rows[7]['records'],rows[4]['records'])

    def test_bolt_and_nut_transitions_have_different_effective_dates(self):
        bolt, washer, now, later=review(dict(standard_checks=[
            'GB/T 5782-2000 M12×55','GB/T 97.1-2002 12',
            'GB/T 6170-2015 M12', 'GB/T 6170-2026 M12']))
        self.assertEqual(bolt['history'][0]['edition'],'GB/T 5782-2016')
        self.assertEqual(bolt['records'][0]['edition'],'GB/T 5782-2025')
        self.assertEqual(washer['status'],'current_in_snapshot')
        self.assertEqual([q['status'] for _,q in alerts([bolt,washer,now,later])],
                         ['superseded','pending'])
        self.assertEqual(now['related'][0]['effective'],'2027-03-01')
        self.assertEqual(now['related'][0]['relation'],'scheduled')
        self.assertEqual(later['related'][0]['edition'],now['reference'])
        self.assertEqual(later['related'][0]['relation'],'applicable_in_snapshot')
        self.assertLessEqual(now['records'][0]['effective'],SNAPSHOT)
        self.assertGreater(later['records'][0]['effective'],SNAPSHOT)
        self.assertEqual(resolve('GB/T 6170-2000')['records'],now['records'])
        self.assertEqual(resolve('GB/T 6170')['status'],'undated')

    def test_all_records_have_checkable_provenance(self):
        for code, edition in _ENTRIES.items():
            self.assertEqual(list(references(code)), [code])
            self.assertEqual(resolve(code)['records'], [edition])
            date.fromisoformat(edition['effective'])
            self.assertTrue(edition['url'].startswith('https://std.samr.gov.cn/gb/search/gbDetailed'))
        self.assertFalse(set(_ENTRIES).intersection(_REPLACED))
        for code in _REPLACED:
            self.assertEqual(list(references(code)), [code])
            self.assertEqual(resolve(code)['status'], 'superseded')

    def test_multistep_and_uncertain_references(self):
        cast = resolve('GB/T 6414-1986')
        self.assertEqual([r['edition'] for r in cast['history']],
                         ['GB/T 6414-1999', 'GB/T 6414-2017'])
        self.assertEqual(cast['records'][0]['edition'], 'GB/T 42124.3-2025')
        self.assertEqual(resolve('GB/T 1800.4-1999')['records'][0]['edition'],
                         'GB/T 1800.2-2020')
        self.assertEqual(resolve('GB 131-1983')['records'][0]['edition'], 'GB/T 131-2006')
        for ref in ['GB/T 307.2-2017', 'GB/T 4604-2012', 'GB/T 10095-1923']:
            row = resolve(ref)
            self.assertEqual((row['records'], row['status']), ([], 'unknown'))
            self.assertTrue(row['related'])
            self.assertTrue(all(q['relation'] == 'check_number' for q in row['related']))

    def test_no_number_guessing(self):
        self.assertEqual(list(references('GB/T 1804-m，按ＧＢ／Ｔ　１４６９０－１９９３，gbt 192—2025。')),
                         ['GB/T 1804', 'GB/T 14690-1993', 'GB/T 192-2025'])
        self.assertEqual(list(references('ISO 128, JB/T 192-2003, ANSI, XGB/T 131-2006, GB/Z 1')), [])
        self.assertEqual(resolve('GB 1184-1980')['records'][0]['edition'], 'GB/T 1184-1996')
        self.assertEqual(resolve('GB/T 1184-1980')['status'], 'unknown')
        self.assertEqual(resolve('GB/T 131-93')['status'], 'unknown')
        self.assertEqual(resolve('GB/T 131')['status'], 'undated')
        self.assertEqual(resolve('GB/T 1800.2-2019')['records'], [])

    def test_successors_can_renumber_or_split(self):
        self.assertEqual(resolve('GB/T 6414-2017')['records'][0]['edition'],'GB/T 42124.3-2025')
        self.assertEqual(resolve('GB/T 1801-2009')['records'][0]['edition'],'GB/T 1800.1-2020')
        self.assertEqual([z['edition'] for z in resolve('GB/T 4458.1-1984')['records']],
                         ['GB/T 4458.1-2002', 'GB/T 4458.6-2002'])
        self.assertEqual(resolve('GB/T 4459.6-1996')['status'],'superseded')
        self.assertEqual([z['edition'] for z in resolve('GB/T 4459.6-1996')['related']],
                         ['GB/T 4459.8-2009'])

    def test_publication_alone_does_not_set_an_effective_date(self):
        old, new = (resolve(k) for k in ('GB/T 131-2006', 'GB/T 48124.1-2026'))
        self.assertEqual(old['status'],'current_in_snapshot')
        self.assertEqual(new['status'],'pending')
        self.assertEqual(new['records'][0]['effective'],'2027-01-01')
        self.assertGreater(new['records'][0]['effective'], SNAPSHOT)
        self.assertEqual(resolve('GB/T 4459.1-1995')['status'],'current_in_snapshot')

    def test_scan_relevant_fields_once_without_rewriting_or_echoing(self):
        data = dict(path='filename GB/T 192-2003', case=dict(
            targets=dict(actions=[dict(spec=dict(standard='GB/T 1800.2-2009'))]),
            answer=dict(geometry='私有工艺按 GB/T 17851-2010，GB/T 17851-2010')),
            requirements=['夹具 GB/T 1800.2-2009','GB/T 197-2018'])
        before = deepcopy(data)
        rows = review(data)
        self.assertEqual(data, before)
        self.assertEqual(len(rows),3)
        self.assertNotIn('私有',str(rows))
        report = build(({},{}),{},stage='inspect',extra=list(alerts(rows)))
        self.assertEqual(report['by_route'],{'standard':2})
        self.assertEqual(len(set(t['id'] for t in report['tasks'])),2)

    def test_standalone_and_mixed_requests(self):
        data = dict(standard_checks=['GB/T 4458.4-2003','GB/T 1182—2008','ISO 286'])
        out = review_plan.review(data)
        self.assertEqual([r['status'] for r in out['standards']],
                         ['current_in_snapshot','superseded','unrecognized'])
        self.assertEqual(len(out['issues']),2)
        self.assertFalse(out['manufacturing_approved'])
        demo = review_plan.example()
        self.assertNotIn('standards',review_plan.review(demo))
        demo['thread_standard']='GB/T 193-2003'
        self.assertEqual(review_plan.review(demo)['issues'],[])
        with self.assertRaises(ValueError):
            review_plan.review(dict(standard_checks='GB/T 193-2003'))
