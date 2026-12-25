from unittest import TestCase

from process_printed_chain import m_deviation, printed_chain


def readings(components,**options):
    names='ABCDE'[:len(components)]
    data=dict(terms=[[k,1 if k!='B' else -1] for k in names],
              markings={k:dict(nominal=x,symmetric=t) for k,(x,t) in zip(names,components)},
              basis='synthetic check')
    return printed_chain(dict(data,**options))


RSS=dict(independent=True,centered_on_limits=True,equal_coverage=True)


class PrintedChain(TestCase):
    def test_difference_recomputes_from_printed_digits(self):
        r=readings([(119.1,.1),(117.2,.1)],target=[1.4,1.8])
        self.assertEqual('1.9',r['nominal'])
        self.assertEqual(['1.7','2.1'],r['closed'])
        self.assertEqual('-0.3',r['upper_margin'])
        self.assertEqual('hold',r['status'])
        self.assertEqual({'A':'119','B':'117.3'},r['component_extremes'][0])
        self.assertFalse(r['released'] or r['approved'])

    def test_rounded_rss_cannot_approve_a_stack(self):
        components=[(18,.144),(7,.192)]
        r=readings(components,target=[10.76,11.24],rss=RSS)
        self.assertTrue(r['rss']['within_target'])
        self.assertFalse(r['rss']['guaranteed'])
        self.assertFalse(r['feasible'])
        self.assertEqual(['0.24','0.24'],r['rss']['half_width_bounds'])
        high=readings([(18,.145),(7,.192)],target=[10.76,11.24],rss=RSS)
        self.assertFalse(high['rss']['within_target'])
        self.assertEqual('hold',high['status'])

    def test_shared_measurement_cancels_before_spread(self):
        x=readings([(7,.4),(3,.2)],terms=[['A',1],['B',1],['A',-1]],rss=RSS)
        self.assertEqual(['2.8','3.2'],x['closed'])
        self.assertEqual(['0.2','0.2'],x['rss']['half_width_bounds'])
        self.assertNotIn('A',x['component_extremes'][1])

    def test_directed_limits_and_half_of_diameter(self):
        r=readings([],markings=dict(D=dict(nominal=40,deviations=[-.05,0]),
                                    R=dict(nominal=21,fixed=True)),
                   terms=[['D',-.5],['R',1]],minimum=.95)
        self.assertEqual(['1','1.025'],r['closed'])
        self.assertEqual('0.05',r['margin'])
        self.assertTrue(r['feasible'])
        self.assertNotIn('rss',r)

    def test_no_implicit_statistical_assumptions_or_reversed_limits(self):
        for settings in ({'rss':dict(RSS,independent=False)}, {'rss':{}},
                         {'markings':{'A':{'nominal':12,'deviations':[.2,0]}}},
                         {'markings':{'A':{'nominal':12,'fixed':False}}},
                         {'markings':{'A':{'nominal':12,'symmetric':0}}},
                         {'minimum':1,'target':[1,2]}):
            with self.assertRaises(ValueError):
                readings([(12,.2)],**settings)

    def test_table_breakpoints_and_corner_distinction(self):
        for x,y in ((.5,'0.1'),(6,'0.1'),(6.01,'0.2'),(30,'0.2'),(30.1,'0.3'),
                    (120,'0.3'),(121,'0.5'),(400,'0.5'),(400.1,'0.8'),(1000,'0.8'),
                    (1001,'1.2'),(2000,'1.2'),(2001,'2'),(4000,'2')):
            self.assertEqual(y,m_deviation(x,'linear'))
        for x,y in ((.5,'0.2'),(3,'0.2'),(3.1,'0.5'),(6,'0.5'),(9,'1'),(30,'1'),(31,'2')):
            self.assertEqual(y,m_deviation(x,'corner'))
        for x in (0,.49,4001):
            with self.assertRaises(ValueError):
                m_deviation(x,'linear')
