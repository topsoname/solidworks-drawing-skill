import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from practice_review import first, grade, main, sources


def row(i,s='套筒，偏差 0.04 mm',answer='A',**extras):
    return {**dict(id=str(i),question=s,answer=answer,mode='unseen',kind='item'),**extras}


class FirstAttempts(unittest.TestCase):
    def test_keys_cannot_retroactively_change_an_attempt(self):
        a=first([row(1)])
        self.assertNotIn('套筒',json.dumps(a,ensure_ascii=False))
        a['attempts'][0]['answer']='B'
        with self.assertRaises(ValueError):grade([a],{})
        with self.assertRaises(ValueError):first([row(1,key='A')])
        with self.assertRaises(ValueError):first([row(1,kind='drawing')])

    def test_conflicting_keys_withhold_every_copy_before_scoring(self):
        a=first([row(1),row(2,'套筒, 偏差 0.04 mm')])
        b=first([row(3,mode='repeat')])
        result=grade([a,b],{str(i):dict(answer=x) for i,x in enumerate('ABA',1)})
        c=result['counts']['item']
        self.assertEqual((c['fresh'],c['other'],c['unresolved']),(1,2,1))
        self.assertIsNone(c['accuracy'])
        self.assertEqual(c['coverage'],0)
        self.assertEqual(result['review'],['1'])
        self.assertTrue(all(r['reason']=='conflicting_keys' for r in result['results']))

    def test_keep_case_sign_figure_and_edition_separate(self):
        a=first([row(1,'H7'),row(2,'h7'),row(3,'+8'),row(4,'-8'),
                 row(5,kind='view',figure='a'),row(6,kind='view',figure='b'),
                 row(7,context='edition1'),row(8,context='edition2')])
        c=grade([a],{})['counts']
        self.assertEqual(c['view']['fresh'],2)
        self.assertEqual(c['item']['fresh'],6)

    def test_disclose_missing_wrong_and_hinted_rows(self):
        a=first([row(1,'p1',mode='hint',family='p'),row(2,'p2',family='p'),
                 row(3,'q1',family='q'),row(4,'q2',family='q'),row(5,'r'),
                 row(6,'s'),row(7,'t'),row(8,'u',mode='archive')])
        keys={'3':dict(answer='B'),'4':dict(answer='A'),'5':dict(answer='A'),
              '6':dict(answer='A',hold='uncertain drawing')}
        res=grade([a],keys)
        c=res['counts']['item']
        self.assertEqual((c['fresh'],c['other'],c['scored'],c['unresolved']),(4,4,2,2))
        self.assertEqual((c['coverage'],c['accuracy']),(.5,.5))
        self.assertEqual(res['results'][3]['related'],'3')
        self.assertNotIn('reason',res['results'][3])

    def test_version_change_requires_clause_review_and_correct_first_answer(self):
        # Synthetic metadata tests bookkeeping, not actual clause contents.
        ed=dict(old='GB/T 1800.2-2009',current='GB/T 1800.2-2020',old_clause='fixture old',
                current_clause='fixture new',reason='synthetic test',answer='A')
        a=first([row(1,'x'),row(2,'y'),row(3,'z',answer='C'),row(4,'a')])
        keys={'1':dict(answer='B',edition=ed),'2':dict(answer='B',edition=dict(ed,reason='')),
              '3':dict(answer='B',edition=ed),'4':dict(answer='B',edition=dict(ed,current='GB/T 1182-2018'))}
        c=grade([a],keys)['counts']['item']
        self.assertEqual((c['correct'],c['edition'],c['wrong'],c['unresolved']),(1,1,1,2))

    def test_cli_and_no_overwrite(self):
        with TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            p=Path(temp)
            (p/'a').write_text(json.dumps([row(1)]),encoding='utf-8')
            (p/'b').write_text('{"1":{"answer":"A"}}',encoding='utf-8')
            with patch.object(sys,'argv',['p','first',str(p/'a'),str(p/'first')]):
                main()
                with self.assertRaises(FileExistsError):main()
            with patch.object(sys,'argv',['p','score',str(p/'first'),'--keys',str(p/'b'),'--out',str(p/'r')]):
                main()
            self.assertEqual(json.loads((p/'r').read_text(encoding='utf-8'))['counts']['item']['correct'],1)

    def test_probe_catches_renamed_paper_before_scoring(self):
        with TemporaryDirectory() as temp,redirect_stdout(io.StringIO()):
            p=Path(temp)
            seen=p/'seen'
            file=p/'first.pdf'
            file.write_bytes(b'questions')
            alt=p/'new-name.pdf'
            alt.write_bytes(file.read_bytes())
            extra=p/'other.pdf'
            extra.write_bytes(b'other questions')
            with patch.object(sys,'argv',['p','remember',str(file),'--history',str(seen)]):
                main()
            out=io.StringIO()
            with patch.object(sys,'argv',['p','probe',str(alt),str(extra),str(file),
                              '--history',str(seen)]),redirect_stdout(out):
                main()
            reviewed=json.loads(out.getvalue())
            self.assertEqual([r['status'] for r in reviewed],['known','check_content','same_batch'])
            self.assertEqual(reviewed[0]['match'],file.name)
            self.assertEqual(len(list(seen.iterdir())),1)
            source=p/'questions'
            source.write_text(json.dumps([row(1),row(2,mode='hint')]),encoding='utf-8')
            for n,src,expect in [('x',alt,'repeat'),('y',extra,'unseen'),('z',extra,'repeat')]:
                with patch.object(sys,'argv',['p','first',str(source),str(p/n),
                                              '--source',str(src),'--history',str(seen)]):
                    main()
                self.assertEqual([v['mode'] for v in json.loads((p/n).read_text(encoding='utf8'))['attempts']],
                                 [expect,'hint'])
            empty=p/'empty'
            empty.touch()
            with self.assertRaises(ValueError):sources([empty],seen)
            with self.assertRaises(ValueError):sources([file],p/'absent')

    def test_individual_credit_is_not_a_combined_answer(self):
        batch=first([row(1,'q'),row(2,'q',answer='B'),row(3,'m',answer=['A','B']),
                     row(4,'n',answer='AB'),row(5,'p'),row(6,'q2',answer='B')])
        opts=dict(accepted=['A','B'],publication='official correction')
        keys={'1':opts,'2':dict(opts,accepted=['B','A']),'3':opts,'4':opts,
              '5':dict(opts,prior='older scan'),'6':dict(answer='B',prior='previous')}
        r=grade([batch],keys)
        self.assertEqual([v['status']for v in r['results']],['correct','correct','wrong','wrong','correct','correct'])
        self.assertEqual(r['counts']['item']['fresh'],3)
        self.assertEqual(r['results'][4]['prior'],'older scan')
        self.assertNotIn('prior',batch['attempts'][4])
        keys['2']=dict(answer='B')
        self.assertEqual(grade([batch],keys)['results'][0]['reason'],'conflicting_keys')
        for bad in (dict(accepted=['A','B']),dict(opts,edition={}),dict(opts,answer='B'),
                    dict(opts,accepted='AB'),dict(opts,accepted=['A','A']),dict(opts,prior='')):
            with self.assertRaises(ValueError):grade([batch],{'1':bad})
