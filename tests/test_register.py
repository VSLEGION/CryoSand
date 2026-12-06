"""WP4 (PHASE3.md): the parameter register obeys its schema. Property-free -- it
reads data/parameters.yaml only and calls no CoolProp."""
from cryosand import register as R


def test_register_loads_entries():
    """The register parses into a non-empty set of named numeric entries."""
    entries = R.load_register()
    assert entries
    # a few known entries are present and reach into nested sections
    assert "cryocooler.eta_carnot.Hydrogen" in entries
    assert "mli.blanket.k_eff" in entries
    assert "radiator.view_factor_sun" in entries        # WP3 option entry
    assert "pk2003.mli_degradation" in entries          # WP4 benchmark entry


def test_register_schema():
    """Every entry has a valid status and brackets its value where not sourced
    (PHASE3.md WP4: value, low, high, unit, source, status, note)."""
    assert R.schema_problems(R.load_register()) == []


def test_every_entry_has_every_field():
    """Each entry is complete and correctly typed -- no missing field."""
    for name, e in R.load_register().items():
        assert isinstance(e.value, float), name
        assert isinstance(e.low, float) and isinstance(e.high, float), name
        assert isinstance(e.unit, str), name
        assert isinstance(e.source, str), name
        assert isinstance(e.note, str), name
        assert e.status in R.STATUS, name


def test_scenario_sections_are_not_parameters():
    """baseline/environments are configuration, not tunable parameters: no entry
    is drawn from them."""
    for name in R.load_register():
        assert not name.startswith("baseline.")
        assert not name.startswith("environments.")


def test_sourced_entries_cite_a_source():
    """A 'sourced' entry must actually name its source."""
    for name, e in R.load_register().items():
        if e.status == "sourced":
            assert e.source, f"{name} is sourced but names no source"


def test_unsourced_entries_carry_provenance():
    """Every provisional entry that is swept (has a real range) says where its
    value and range come from -- a note or a source -- so an un-sourced number
    can never slip silently into a published result. Most say SOURCE NEEDED."""
    for name, e in R.load_register().items():
        if e.status == "provisional" and e.has_range:
            assert e.note or e.source, f"{name}: ranged provisional with no note or source"
