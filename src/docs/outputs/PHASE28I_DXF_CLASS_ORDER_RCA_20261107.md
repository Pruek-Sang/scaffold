# Actual DXF Class Order Determinism RCA

Status: GENERAL_REPAIR_IMPLEMENTED;SCOPED_CLASS_CONTROLS_PASS;FULL_NATIVE_CLOUD_OPEN.
Parent:PHASE28I_E201_ROUTING_THROUGHPUT_RCA_20261027.md.

Portable actual5member class-order controls now genuine5FAIL20.54s BEFORE
serializer edit;raw scratch/phase28i-actual-class-order-red-20261107.log/xml.
All fail CAD_CLASS_REGISTRATION_ORDER_NONDETERMINISTIC with real source docs
and opposite legal class insertion orders,no mocked clock/core/global option.

First combined run after implementation328PASS5FAIL717.05s,raw scratch/
phase28i-e201-index-and-class-first-20261107.log/xml. All5full serialized
left/right class-order equality checks now pass. Their additional comparison
of a library OPEN/SAVE roundtrip against untouched raw CAD was an authoring
precondition error:ezdxf legitimately advances HANDSEED during load/save
(actual AARCH10AB->1167,structural1C0->1C2). Confirmed all15complete CLASS
records/attributes remain identical for every actual member. Restrict that
mutation-unit comparison to EXACT full class records plus sorted keys and
full serialized left/right bytes. Do not whitelist HANDSEED in the separate
normal-generator old-content parity test;it already PASSED with every raw
section/tag preserved except class ordering/two derived GUIDs. TWO fresh
whole-generator CAD-byte repeats and all source/numeric/standard proofs also
already passed. This is a test lifecycle correction,not a production change,
evidence-file rewrite or dropped byte-determinism requirement.

## Actual Evidence

Portable actual source/work tests BEFORE any router/serializer edit produced
2FAIL19PASS154.68s. Log/XML:scratch/phase28i-e201-portable-work-red-20261107.*.
The real repeated-work failure remains131821checks versus87653unique pairs.
The full frozen-source replay independently passed old/new package truth,
source immutability and full drawing-model equality,but failed strict CAD
byte comparison against retained successful replay0848ce34... .

Source fixture phase28i_e201_actual_budget_source_20261107.zip SHA
e5d282f573a4357212f26cc9b213741380f223d7fa2134433e581681f9c7a88f
contains exact source c85b5d9c...,captured real exception,prepared real hint
subdomain and successful BEFORE package. It is genuine retained LOCAL source/
engine evidence,not a new persisted API export or Cloud.1,551,184bytes;no PNGs.

Independent raw DXF section/tag comparison on ALL5CAD members shows ONLY
HEADER and CLASSES differ. All other section tags are identical. CLASSES has
the same15complete records/attributes;the final LAYOUT and ACDBPLACEHOLDER
records swap order between the standalone captured process and pytest replay.
The HEADER differences are the two content-derived GUID values. Loading the
DXF with ezdxf resets TDCREATE in memory;those observed parsed-header clock
differences are NOT raw date-tag changes or evidence of a new timestamp bug.

## Owning Data Flow

DXFGenerator.write_buffer / discipline assembler ->
cad_export_metadata.serialize_cad_document -> document.write ->
ezdxf ClassesSection.export_dxf iterates self.classes.values() insertion order
-> raw tag normalization -> content hash -> FINGERPRINTGUID/VERSIONGUID.

Confirmed installed primary source:ezdxf ClassesSection stores records in an
OrderedDict keyed by(name,cpp_class_name);multiple records may share name with
different C++ class names. Existing SCAFFOLD normalizes clocks/GUID placeholders
and library timestamp markers but does not canonicalize class record order.
Therefore a semantically unordered library-registration order changes the
whole content ID across otherwise equal real generation contexts. The older
metadata16PASS did not exercise this actual class-order permutation.

## Red And General Repair Contract

1. Before production edit,serialize two copies of each actual source CAD with
   opposite legal insertion order of the SAME real class records. Real clocks,
   real serializer,no monkeypatch/mock/global library switch. Require exact
   full byte equality and full class-record preservation/canonical ordering.
2. Sort complete final CLASSES records before content hashing,using structured
   DXF tag groups and BOTH name/C++class key. Preserve every original record/
   attribute/all other sections;fail closed on malformed/duplicate exact keys.
   No project IDs,captured class priority list or preferred archived order.
3. The immutable old archive is a semantic/geometry reference and a negative
   for the NEW canonical record-order criterion,not a raw-byte golden to force
   arbitrary historical library order. Do not modify its bytes. Compare EVERY
   original raw section/tag,allowing ONLY record ordering and the two derived
   GUID values;all full class attributes/numbers/geometry remain identical.
4. Require TWO fresh complete same-input engine generations to match every CAD
   byte,full drawing model/calculation/standard proofs and source immutability.
   This replaces the impossible raw-order expectation with stronger actual
   fresh determinism plus strict old graphic/content parity,not a generic
   metadata/geometry waiver or evidence-file normalization.
5. Register portable tests in the SAME CAD CI suite;run existing metadata,
   geometry/routing/final-ink controls,full regression/actual API/native and
   exact-SHA Cloud/live. No old native proof rebound to new bytes.

The producer-work fixture is now registered in scratch/ci/cad_shards.py,but
has NOT executed in hosted CI. Source freeze for the previous complete3627CAD/
61API baseline ENDED after both audits preserved FAIL at unchanged b8d15515... .
Goal ACTIVE;no source/scale/value/font/budget change,external review or deploy.
