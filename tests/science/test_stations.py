from science.stations import parse_minima, pooled_bias, score

SYNOP = ("42255,2023,01,14,03,00,AAXX 14034 42255 32996 01801 10106 20075 40195 333 10185 20095 58050 555 10000=\n"
         "42255,2023,01,14,12,00,AAXX 14124 42255 32996 00000 10154 20064 40166 333 10160 58033=\n"
         "42255,2023,01,15,03,00,AAXX 15034 42255 32996 00000 10102 21016 4//// 333 10160 21015 58/// 555 10000=\n"
         "42255,2023,01,16,03,00,AAXX 16034 42255 32996 00000 10102 20016 333 10160 2//// 555 10000=\n")


def test_minimum_is_read_from_section_333_and_belongs_to_the_evening_before():
    assert parse_minima(SYNOP) == {"2023-01-13": 9.5, "2023-01-14": -1.5}


def test_pooled_bias_uses_only_the_given_nights():
    obs = {("a", "n1"): 2.0, ("b", "n1"): 4.0, ("a", "n2"): -9.0}
    fc = {("a", "n1"): 5.0, ("b", "n1"): 5.0, ("a", "n2"): 5.0}
    assert pooled_bias(obs, fc, {"n1"}) == (-2.0, 2)


def test_score_counts_hits_misses_false_alarms():
    obs = [-1.0, -1.0, 3.0, 3.0]
    pred = [-0.5, 2.0, -0.5, 2.0]
    assert score(obs, pred, 0.0) == {"hits": 1, "misses": 1, "false_alarms": 1, "correct_quiet": 1}
