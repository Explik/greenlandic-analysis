"""AT&T lookup and the lttoolbox .bin reader, on tiny hand-made transducers."""
import gzip
import struct

from agg.att import ApertiumMorph, AttFST, tokenize
from agg.lttoolbox import bin_to_att, read_bin

# analyser: "cat" -> cat<n><sg>, "cats" -> cat<n><pl>; epsilon arc with output
ANALYSER = [
    "0\t1\tc\tc", "1\t2\ta\ta", "2\t3\tt\tt",
    "3\t4\t@0@\t<n>",
    "4\t5\t@0@\t<sg>",
    "4\t6\ts\t<pl>",
    "5", "6",
]
GENERATOR = [
    "0\t1\tc\tc", "1\t2\ta\ta", "2\t3\tt\tt",
    "3\t4\t<n>\t@0@",
    "4\t5\t<sg>\t@0@",
    "4\t6\t<pl>\ts",
    "4\t6\t<pl>\t#x",     # a marked (bad) output, dropped by ApertiumMorph
    "5", "6",
]


def test_tokenize_keeps_tags_whole():
    assert tokenize("cat<n><pl>") == ["c", "a", "t", "<n>", "<pl>"]


def test_lookup_both_directions():
    an, gen = AttFST.from_lines(ANALYSER), AttFST.from_lines(GENERATOR)
    assert an.lookup("cats") == ["cat<n><pl>"]
    assert an.lookup("cat") == ["cat<n><sg>"]
    assert an.lookup("dog") == []
    assert sorted(gen.lookup("cat<n><pl>")) == ["cat#x", "cats"]


def test_apertium_morph_lowercase_fallback_and_marked_forms(tmp_path):
    for name, lines in (("analyser.att.gz", ANALYSER), ("generator.att.gz", GENERATOR)):
        with gzip.open(tmp_path / name, "wt", encoding="utf8") as fh:
            fh.write("\n".join(lines) + "\n")
    m = ApertiumMorph.load(tmp_path)
    assert m.analyse("Cats") == [("cat<n><pl>", 0.0)]
    assert m.generate("cat<n><pl>") == ["cats"]


def test_apertium_morph_lemma_inflected_like_a_donor():
    # "cot" is in the dictionary under a wrong paradigm (a verb only); it inflects like "cat"
    analyser = ANALYSER + ["0\t7\tc\tc", "7\t8\to\to", "8\t9\tt\tt", "9\t10\t@0@\t<vblex>", "10"]
    m = ApertiumMorph(AttFST.from_lines(analyser), AttFST.from_lines(GENERATOR), like={"cot": "cat"})
    assert m.analyse("cot") == [("cot<n><sg>", 0.0)]
    assert m.analyse("Cots") == [("cot<n><pl>", 0.0)]
    assert m.analyse("cats") == [("cat<n><pl>", 0.0)]
    assert m.generate("cot<n><pl>") == ["cots"]
    assert m.generate("cat<n><pl>") == ["cats"]


def test_epsilon_loop_terminates():
    fst = AttFST.from_lines(["0\t0\t@0@\t@0@", "0\t1\ta\tb", "1"])
    assert fst.lookup("a") == ["b"]


# --------------------------------------------------------------------------
# lttoolbox binary
# --------------------------------------------------------------------------

def mb(n: int) -> bytes:
    """lttoolbox multibyte encoding."""
    if n < 0x40:
        return bytes([n])
    if n < 0x4000:
        return bytes([0x40 | (n >> 8), n & 0xFF])
    if n < 0x400000:
        return bytes([0x80 | (n >> 16), (n >> 8) & 0xFF, n & 0xFF])
    return bytes([0xC0 | (n >> 24), (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])


def string(s: str) -> bytes:
    return mb(len(s)) + b"".join(mb(ord(c)) for c in s)


def test_read_bin_and_convert(tmp_path):
    # tags: <n> (-1), <pl> (-2); pairs: (a,a) (b,b) (eps,<n>) (s,<pl>)
    tags = ["n", "pl"]
    bias = len(tags)
    pairs = [(ord("a"), ord("a")), (ord("b"), ord("b")), (0, -1), (ord("s"), -2)]
    data = b"LTTB" + struct.pack("<Q", 0) + string("ab")
    data += mb(len(tags)) + b"".join(string(t) for t in tags)
    data += mb(len(pairs)) + b"".join(mb(x + bias) + mb(y + bias) for x, y in pairs)
    # one section: states 0 -a-> 1 -b-> 2 -eps:<n>-> 3 -s:<pl>-> 4 ; finals 3 and 4
    data += mb(1) + string("main@standard")
    data += mb(0)                       # initial
    data += mb(2) + mb(3) + mb(1)       # finals (delta-coded): 3, 4
    data += mb(5)                       # number of states
    data += mb(1) + mb(0) + mb(1)       # state 0: pair 0 -> +1
    data += mb(1) + mb(1) + mb(1)       # state 1: pair 1 -> +1
    data += mb(1) + mb(2) + mb(1)       # state 2: pair 2 -> +1
    data += mb(1) + mb(3) + mb(1)       # state 3: pair 3 -> +1
    data += mb(0)                       # state 4
    src = tmp_path / "x.bin"
    src.write_bytes(data)

    b = read_bin(src)
    assert b.tags == ["<n>", "<pl>"]
    assert b.sections["main@standard"].finals == {3: 0.0, 4: 0.0}

    bin_to_att(src, tmp_path / "x.att.gz")
    fst = AttFST(tmp_path / "x.att.gz")
    assert fst.lookup("ab") == ["ab<n>"]
    assert fst.lookup("abs") == ["ab<n><pl>"]


def test_apertium_morph_reads_a_preverb_on_a_known_verb():
    # "hoz" is a verb; "elhoz" is not in the dictionary
    lines = ["0\t1\th\th", "1\t2\to\to", "2\t3\tz\tz", "3\t4\t@0@\t<vblex>", "4"]
    gen = ["0\t1\th\th", "1\t2\to\to", "2\t3\tz\tz", "3\t4\t<vblex>\t@0@", "4"]
    m = ApertiumMorph(AttFST.from_lines(lines), AttFST.from_lines(gen), preverbs=("el",))
    assert m.analyse("elhoz") == [("elhoz<vblex>", 0.0)]
    assert m.generate("elhoz<vblex>") == ["elhoz"]
    assert m.analyse("elxyz") == []
