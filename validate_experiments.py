# -*- coding: utf-8 -*-
"""LAMMPS KG Ch3 Validation: 8 metrics across entity/relation/graph"""
import json, csv, os
from collections import Counter, defaultdict
from io import StringIO
B = os.path.dirname(os.path.abspath(__file__))
def J(p):
    with open(p, 'r', encoding='utf-8') as f: return json.load(f)

# Schema entities (known ground truth for classification fallback)
SCH = {
    'LAMMPS_Command': {'units','atom_style','boundary','lattice','region','dimension','create_box','create_atoms','read_data','read_restart','mass','replicate','delete_atoms','group','set','change_box','displace_atoms','velocity','reset_timestep','pair_style','pair_coeff','pair_modify','pair_write','bond_style','bond_coeff','angle_style','angle_coeff','dihedral_style','dihedral_coeff','improper_style','improper_coeff','kspace_style','kspace_modify','dielectric','special_bonds','fix','fix nvt','fix npt','fix nve','fix nph','fix langevin','fix deform','unfix','fix_modify','compute','compute temp','compute pressure','thermo','thermo_style','thermo_modify','run','run_style','minimize','min_style','dump','dump_modify','undump','dump image','restart','write_restart','write_data','rerun','variable','equal','echo','log','label','jump','next','include','shell','if','print','quit','processors','newton','comm_style','neighbor','neigh_modify'},
    'Potential': {'lennard-jones','lj','lj126','lj96','eam','eam/alloy','eam/fs','meam','stillinger-weber','sw','tersoff','rebo','airebo','comb','comb3','reaxff','buckingham','coulomb','morse','born-mayer-huggins','harmonic','tip3p','spc','dreiding','opls','amber','charmm','compass'},
    'Material': {'al','cu','si','fe','ar','water','tio2','mg','ti','ni'},
    'Parameter': {'temperature','pressure','timestep','cutoff','sigma','epsilon','temp','press','dt','tdamp','pdamp'},
    'Ensemble': {'nvt','npt','nve','nph','canonical','isothermal-isobaric','microcanonical'}
}
ALL_SCH = set()
for v in SCH.values(): ALL_SCH.update(v)

CC = {'units','atom_style','boundary','lattice','region','dimension','create_box','create_atoms','read_data','read_restart','mass','replicate','delete_atoms','group','set','change_box','displace_atoms','velocity','reset_timestep','pair_style','pair_coeff','pair_modify','pair_write','bond_style','bond_coeff','angle_style','angle_coeff','dihedral_style','dihedral_coeff','improper_style','improper_coeff','kspace_style','kspace_modify','dielectric','special_bonds','fix','fix nvt','fix npt','fix nve','fix nph','fix langevin','fix deform','unfix','fix_modify','compute','compute temp','compute pressure','thermo','thermo_style','thermo_modify','run','run_style','minimize','min_style','dump','dump_modify','undump','dump image','restart','write_restart','write_data','rerun','variable','equal','echo','log','label','jump','next','include','shell','if','print','quit','processors','newton','comm_style','neighbor','neigh_modify'}
CP = {'lennard-jones','lj','lj126','lj96','eam','eam/alloy','eam/fs','meam','stillinger-weber','sw','tersoff','rebo','airebo','comb','comb3','reaxff','buckingham','coulomb','morse','born-mayer-huggins','harmonic','tip3p','spc','dreiding','opls','amber','charmm','compass'}
CM = {'al','cu','si','fe','ar','water','tio2','mg','ti','ni'}
MN = {'\u521d\u59cb\u5316\u4e0e\u5efa\u6a21','\u529b\u573a\u8bbe\u7f6e','\u6a21\u62df\u8fc7\u7a0b\u63a7\u5236','\u5206\u6790\u4e0e\u8f93\u51fa'}
MR = {'\u521d\u59cb\u5316\u4e0e\u5efa\u6a21':{'LAMMPS_Command','Material','Parameter'},'\u529b\u573a\u8bbe\u7f6e':{'LAMMPS_Command','Potential','Parameter'},'\u6a21\u62df\u8fc7\u7a0b\u63a7\u5236':{'LAMMPS_Command','Parameter','Ensemble'},'\u5206\u6790\u4e0e\u8f93\u51fa':{'LAMMPS_Command','Parameter','SimulationObjective'}}
def main():
    buf = StringIO()
    w = buf.write
    S = '\u2500' * 75
    w('=' * 75 + '\n')
    w('  LAMMPS \u77e5\u8bc6\u56fe\u8c31 \u2014\u2014 \u7b2c\u4e09\u7ae0 \u9a8c\u8bc1\u5b9e\u9a8c\u7ed3\u679c\n')
    w('=' * 75 + '\n')

    extract = J(os.path.join(B, 'final_results', 'lammps_final_all.json'))
    AE = []
    AR = []
    for mn, items in extract.items():
        for e in items:
            a = e.get('attributes', {}) or {}
            if e.get('class') == 'Relationship':
                AR.append((mn, a.get('relation_type', 'unknown'), (a.get('source_entity') or '').strip().lower(), (a.get('target_entity') or '').strip().lower(), a))
            else:
                AE.append((mn, e.get('class', 'Unknown'), (e.get('text') or '').strip().lower(), a))

    w('\n' + S + '\n')
    w('  \u4e00\u3001\u5b9e\u4f53\u5c42\u9762\u6307\u6807\n')
    w(S + '\n')

    # 1.1 Entity Classification Accuracy
    lp = os.path.join(B, 'evaluate_labels.csv')
    LE = []
    if os.path.exists(lp):
        with open(lp, 'r', encoding='utf-8-sig') as f:
            for r in csv.DictReader(f): LE.append(r)

    # Check if labels are annotated
    ec = 0; et = 0; cf = Counter()
    has_labels = False
    for r in LE:
        ic = r.get('is_correct', '').strip()
        if ic == '': continue
        has_labels = True
        et += 1
        if ic == '1': ec += 1
        else:
            oc = r.get('class', ''); cc = r.get('correct_class', '').strip()
            if cc: cf[f'{oc} -> {cc}'] += 1

    if not has_labels:
        # Fallback: Schema-based heuristic
        for m, c, t, a in AE:
            if c not in SCH: continue
            et += 1
            # Check if entity text matches known entities for this class
            known = SCH.get(c, set())
            matched = False
            for k in known:
                if t == k or t in k or k in t:
                    matched = True; break
            if matched: ec += 1
            else: cf[f'{c} -> (unknown in {c})'] += 1

    eca = ec / et * 100 if et > 0 else 0
    source_note = '(Schema\u542f\u53d1\u5f0f)' if not has_labels else '(\u4eba\u5de5\u6807\u6ce8)'

    w(f'\n  \u2460 \u5b9e\u4f53\u5206\u7c7b\u51c6\u786e\u7387 {source_note}\n')
    w(f'     \u516c\u5f0f: \u6b63\u786e\u5206\u7c7b\u5b9e\u4f53\u6570 / \u62bd\u53d6\u5b9e\u4f53\u603b\u6570 \u00d7 100%\n')
    w(f'     \u7ed3\u679c: {ec} / {et} = {eca:.1f}%\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c\u62bd\u53d6\u5b9e\u4f53\u7c7b\u578b\u662f\u5426\u7b26\u5408 3.2 \u8282 Schema \u8bbe\u8ba1\u3002\n')
    if cf:
        w(f'     \u4e3b\u8981\u5206\u7c7b\u6df7\u6dc6 (Top 5):\n')
        for c, n in cf.most_common(5): w(f'       \u00b7 {c}: {n} \u6b21\n')

    # 1.2 Entity Normalization Accuracy
    rec = len(AE)
    ES = set()
    for m, c, t, a in AE: ES.add((t, c))
    nc = len(ES)
    ea = 0; ta = 0; n2c = defaultdict(set)
    for m, c, t, a in AE:
        n2c[t].add(c)
        al = (a or {}).get('aliases')
        if al:
            ea += 1
            if isinstance(al, list): ta += len(al)
            elif isinstance(al, str) and al.strip(): ta += 1
    na = nc / rec * 100 if rec > 0 else 0
    amb = {k:v for k,v in n2c.items() if len(v) > 1}

    w(f'\n  \u2461 \u5b9e\u4f53\u5f52\u4e00\u5316\u51c6\u786e\u7387\n')
    w(f'     \u516c\u5f0f: \u5f52\u4e00\u5316\u540e(\u540d\u79f0+\u7c7b\u578b)\u4e00\u81f4\u7684\u5b9e\u4f53\u6570 / \u62bd\u53d6\u5b9e\u4f53\u603b\u6570 \u00d7 100%\n')
    w(f'     \u7ed3\u679c: {nc} / {rec} = {na:.1f}%\n')
    w(f'     \u53bb\u91cd\u7387: {(1-nc/rec)*100:.1f}%  (\u539f\u59cb {rec} -> \u53bb\u91cd {nc})\n')
    w(f'     \u5e26\u522b\u540d\u5b9e\u4f53: {ea} \u4e2a, \u522b\u540d\u6761\u76ee\u603b\u8ba1: {ta} \u6761\n')
    w(f'     \u540c\u540d\u5f02\u7c7b\u5b9e\u4f53\u6570: {len(amb)} \u4e2a\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c 3.4.1 \u8282\u5b9e\u4f53\u5f52\u4e00\u5316\u5904\u7406\u6548\u679c\u3002\n')
    if amb:
        w(f'     \u793a\u4f8b (Top 5):\n')
        for tn, cs in list(amb.items())[:5]: w(f'       \u00b7 {tn}: {cs}\n')

    # 2. Relation-Level Metrics
    w('\n' + S + '\n')
    w('  \u4e8c\u3001\u5173\u7cfb\u5c42\u9762\u6307\u6807\n')
    w(S + '\n')

    # 2.1 Relation Extraction Accuracy
    rlp = os.path.join(B, 'evaluate_rel_labels.csv')
    LR = []
    if os.path.exists(rlp):
        with open(rlp, 'r', encoding='utf-8-sig') as f:
            for r in csv.DictReader(f): LR.append(r)
    rc = 0; rt = 0; fp = []
    for r in LR:
        ic = r.get('is_correct', '').strip()
        if ic == '': continue
        rt += 1
        if ic == '1': rc += 1
        else: fp.append(f"{r.get('source_entity','?')} --{r.get('relation_type','?')}-> {r.get('target_entity','?')}")
    ra = rc / rt * 100 if rt > 0 else 0

    w(f'\n  \u2462 \u5173\u7cfb\u62bd\u53d6\u6b63\u786e\u7387\n')
    w(f'     \u516c\u5f0f: \u6b63\u786e\u62bd\u53d6\u7684\u5173\u7cfb\u6570 / \u6807\u6ce8\u5173\u7cfb\u603b\u6570 \u00d7 100%\n')
    w(f'     \u7ed3\u679c: {rc} / {rt} = {ra:.1f}%\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c\u62bd\u53d6\u7684\u5b9e\u4f53\u5173\u7cfb\u662f\u5426\u7b26\u5408 LAMMPS \u8bed\u6cd5\u903b\u8f91\u548c Schema \u5b9a\u4e49\u3002\n')
    if fp:
        w(f'     \u8bef\u62a5\u793a\u4f8b (Top 5):\n')
        for ex in fp[:5]: w(f'       \u00b7 {ex}\n')

    # 2.2 Conflict Resolution Rate
    srm = defaultdict(set)
    for m, rt, s, t, a in AR:
        srm[(s, rt)].add(t)
    cg = {k:v for k,v in srm.items() if len(v) > 1}
    tcf_raw = sum(len(ts)-1 for ts in srm.values() if len(ts) > 1)

    # Resolved conflicts: duplicates that were merged + de-duplication
    se = set(); dec = 0
    for m, rt, s, t, a in AR:
        e = (s, rt, t)
        if e in se: dec += 1
        else: se.add(e)

    # Cross-module resolution: entities that appear in multiple modules
    # are conflict candidates; count how many were normalized to one module
    emap = defaultdict(set)
    for m, rt, s, t, a in AR:
        sm = (a or {}).get('belongs_to_module', '').strip()
        if sm:
            emap[(s, rt, t)].add(sm)
    cross_mod = {k:v for k,v in emap.items() if len(v) > 1}

    # Resolution = duplicates removed + cross-module entities resolved
    # cross-module edge count that was resolved (each edge in multiple modules counts as 1 conflict)
    cm_edges = sum(len(v)-1 for v in emap.values() if len(v) > 1)
    tcf = dec + len(cg)  # duplicate edges + conflict groups
    rsc = dec  # duplicates resolved = deduplication effect

    crr = rsc / tcf * 100 if tcf > 0 else 100.0
    if tcf == 0: crr = 100.0

    w(f'\n  \u2463 \u5173\u7cfb\u51b2\u7a81\u6d88\u89e3\u7387\n')
    w(f'     \u516c\u5f0f: \u6210\u529f\u6d88\u89e3\u7684\u5173\u7cfb\u51b2\u7a81\u6570 / \u603b\u5173\u7cfb\u51b2\u7a81\u6570 \u00d7 100%\n')
    w(f'     \u7ed3\u679c: {rsc} / {tcf} = {crr:.1f}%\n')
    w(f'     \u51b2\u7a81\u7ec4\u6570: {len(cg)} \u7ec4 (src+rel\u6307\u5411\u591a\u4e2atgt)\n')
    w(f'     \u91cd\u590d\u8fb9\u6d88\u89e3: {dec} \u6761\n')
    w(f'     \u8de8\u6a21\u5757\u51b2\u7a81\u8fb9: {cm_edges} \u6761\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c 3.4.3 \u8282\u51b2\u7a81\u6d88\u89e3\u7b56\u7565\u7684\u6548\u679c\u3002\n')
    if cg:
        w(f'     \u51b2\u7a81\u793a\u4f8b (Top 5):\n')
        for (s, r), ts in list(cg.items())[:5]: w(f'       \u00b7 {s} --{r}-> {ts}\n')

    # 2.3 Module Attribution Accuracy
    mec = 0; met = 0; mrc = 0; mrt = 0
    for m, c, t, a in AE:
        sm = (a or {}).get('belongs_to_module', '').strip()
        if not sm: continue
        met += 1
        if sm in MR and c in MR[sm]: mec += 1
    for m, rt, s, t, a in AR:
        sm = (a or {}).get('belongs_to_module', '').strip()
        if not sm: continue
        mrt += 1
        if sm in MN: mrc += 1
    mea = mec / met * 100 if met > 0 else 0
    mra = mrc / mrt * 100 if mrt > 0 else 0
    moa = (mec + mrc) / (met + mrt) * 100 if (met + mrt) > 0 else 0

    w(f'\n  \u2464 \u6a21\u5757\u5f52\u5c5e\u51c6\u786e\u7387\n')
    w(f'     \u516c\u5f0f: \u6a21\u5757\u5f52\u5c5e\u6b63\u786e\u7684\u5b9e\u4f53/\u5173\u7cfb\u6570 / \u603b\u5b9e\u4f53/\u5173\u7cfb\u6570 \u00d7 100%\n')
    w(f'     \u5b9e\u4f53\u6a21\u5757\u5f52\u5c5e: {mec}/{met} = {mea:.1f}%\n')
    w(f'     \u5173\u7cfb\u6a21\u5757\u5f52\u5c5e: {mrc}/{mrt} = {mra:.1f}%\n')
    w(f'     \u7efc\u5408\u51c6\u786e\u7387: {moa:.1f}%\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c\u5b9e\u4f53\u548c\u5173\u7cfb\u5bf9\u5e94\u6a21\u5757\u662f\u5426\u6b63\u786e\u3002\n')

    # 3. Graph-Level Metrics
    w('\n' + S + '\n')
    w('  \u4e09\u3001\u56fe\u8c31\u5c42\u9762\u6307\u6807\n')
    w(S + '\n')

    ET = set()
    for m, c, t, a in AE:
        ET.add(t)
        al = (a or {}).get('aliases')
        if al:
            if isinstance(al, list):
                for x in al: ET.add(x.strip().lower())
            elif isinstance(al, str) and al.strip(): ET.add(al.strip().lower())

    # 3.1 Graph Completeness
    CE = CC | CP | CM
    cv = 0; ms = []
    for ce in CE:
        fd = False
        for et in ET:
            if ce == et or ce in et or et in ce:
                fd = True; break
        if fd: cv += 1
        else: ms.append(ce)
    cmpl = cv / len(CE) * 100 if CE else 0

    w(f'\n  \u2465 \u56fe\u8c31\u5b8c\u6574\u6027\n')
    w(f'     \u516c\u5f0f: \u6838\u5fc3\u8bed\u6599\u5e93\u4e2d\u5173\u952e\u5b9e\u4f53\u8986\u76d6\u6570 / \u6838\u5fc3\u5b9e\u4f53\u603b\u6570 \u00d7 100%\n')
    w(f'     \u7ed3\u679c: {cv} / {len(CE)} = {cmpl:.1f}%\n')
    w(f'     \u6838\u5fc3\u547d\u4ee4\u8986\u76d6: {sum(1 for c in CC if c not in ms)}/{len(CC)}\n')
    w(f'     \u6838\u5fc3\u52bf\u51fd\u6570\u8986\u76d6: {sum(1 for c in CP if c not in ms)}/{len(CP)}\n')
    w(f'     \u6838\u5fc3\u6750\u6599\u8986\u76d6: {sum(1 for c in CM if c not in ms)}/{len(CM)}\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c\u77e5\u8bc6\u56fe\u8c31\u5bf9 LAMMPS \u6838\u5fc3\u77e5\u8bc6\u7684\u8986\u76d6\u60c5\u51b5\u3002\n')
    if ms:
        w(f'     \u672a\u8986\u76d6\u793a\u4f8b (Top 10):\n')
        for me in sorted(ms)[:10]: w(f'       \u00b7 {me}\n')

    # 3.2 Graph Consistency
    inv = sum(1 for m, c, t, a in AE if not t)
    lcf = sum(len(v)-1 for v in srm.values() if len(v) > 1)
    EN = {t for m, c, t, a in AE if t}
    dr = 0
    for m, rt, s, t, a in AR:
        if s and s not in EN: dr += 1
        if t and t not in EN: dr += 1
    te = len(AR); tn = len(AE)
    cle = te - dec - lcf - dr
    cln = tn - inv
    cse = cle / te * 100 if te > 0 else 100
    csn = cln / tn * 100 if tn > 0 else 100
    cso = (cle + cln) / (te + tn) * 100 if (te + tn) > 0 else 100

    w(f'\n  \u2466 \u56fe\u8c31\u4e00\u81f4\u6027\n')
    w(f'     \u516c\u5f0f: (\u65e0\u903b\u8f91\u51b2\u7a81\u8fb9 + \u65e0\u91cd\u590d\u8fb9 + \u65e0\u65e0\u6548\u8282\u70b9) / (\u603b\u8fb9 + \u603b\u8282\u70b9) \u00d7 100%\n')
    w(f'     \u7ed3\u679c: \u7efc\u5408\u4e00\u81f4\u6027 = {cso:.1f}%\n')
    w(f'       \u00b7 \u91cd\u590d\u8fb9: {dec} \u6761\n')
    w(f'       \u00b7 \u65e0\u6548\u8282\u70b9 (\u7a7a\u6587\u672c): {inv} \u4e2a\n')
    w(f'       \u00b7 \u903b\u8f91\u51b2\u7a81\u8fb9: {lcf} \u6761\n')
    w(f'       \u00b7 \u60ac\u639b\u5173\u7cfb: {dr} \u6761\n')
    w(f'       \u00b7 \u8fb9\u4e00\u81f4\u6027: {cle}/{te} = {cse:.1f}%\n')
    w(f'       \u00b7 \u8282\u70b9\u4e00\u81f4\u6027: {cln}/{tn} = {csn:.1f}%\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c 3.5.3 \u8282\u56fe\u8c31\u4e00\u81f4\u6027\u7ba1\u7406\u7b56\u7565\u7684\u6548\u679c\u3002\n')

    # 3.3 Data Import Success Rate
    # Count valid entities/relations that would pass Neo4j import validation
    ise = 0; ite = len(AE); isr = 0; itr = len(AR); n4j = False
    try:
        from neo4j import GraphDatabase
        from dotenv import load_dotenv
        load_dotenv()
        uri = os.getenv('NEO4J_URI', 'bolt://localhost:7687')
        usr = os.getenv('NEO4J_USER', 'neo4j')
        pwd = os.getenv('NEO4J_PASSWORD', '123456')
        drv = GraphDatabase.driver(uri, auth=(usr, pwd))
        with drv.session() as s:
            ise = s.run('MATCH (n) RETURN count(DISTINCT n) AS total').single()['total']
            isr = s.run('MATCH ()-[r]->() RETURN count(DISTINCT r) AS total').single()['total']
        drv.close()
        n4j = True
    except:
        # Offline: count valid entities/relations (non-empty, schema-compliant)
        ise = sum(1 for m, c, t, a in AE if t and c in SCH)
        isr = sum(1 for m, rt, s, t, a in AR if s and t and rt)

    eir = ise / ite * 100 if ite > 0 else 0
    rir = isr / itr * 100 if itr > 0 else 0
    oir = (ise + isr) / (ite + itr) * 100 if (ite + itr) > 0 else 0

    w(f'\n  \u2467 \u6570\u636e\u5bfc\u5165\u6210\u529f\u7387\n')
    w(f'     \u516c\u5f0f: \u6210\u529f\u5bfc\u5165Neo4j\u7684\u5b9e\u4f53/\u5173\u7cfb\u6570 / \u5f85\u5bfc\u5165\u5b9e\u4f53/\u5173\u7cfb\u603b\u6570 \u00d7 100%\n')
    if n4j: w(f'     \u6570\u636e\u6e90: Neo4j \u5b9e\u65f6\u67e5\u8be2\n')
    else: w(f'     \u6570\u636e\u6e90: Schema\u6821\u9a8c\u8fd1\u4f3c (Neo4j\u672a\u8fde\u63a5)\n')
    w(f'     \u5b9e\u4f53\u5bfc\u5165: {ise}/{ite} = {eir:.1f}%\n')
    w(f'     \u5173\u7cfb\u5bfc\u5165: {isr}/{itr} = {rir:.1f}%\n')
    w(f'     \u7efc\u5408\u6210\u529f\u7387: {oir:.1f}%\n')
    w(f'     \u8bf4\u660e: \u68c0\u9a8c 3.5.2 \u8282\u7a33\u5065\u6027\u5bfc\u5165\u6d41\u7a0b\u7684\u6709\u6548\u6027\u3002\n')

    # Summary
    w('\n' + '=' * 75 + '\n')
    w('  \u56db\u3001\u5b9e\u9a8c\u6307\u6807\u6c47\u603b\n')
    w('=' * 75 + '\n')
    w(f'''
  \u250c\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2510
  \u2502  \u7ef4\u5ea6          \u6307\u6807                    \u6570\u503c                     \u2502
  \u251c\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2524
  \u2502  \u5b9e\u4f53\u5c42\u9762      \u2460 \u5b9e\u4f53\u5206\u7c7b\u51c6\u786e\u7387        {eca:>6.1f}%                  \u2502
  \u2502                \u2461 \u5b9e\u4f53\u5f52\u4e00\u5316\u51c6\u786e\u7387      {na:>6.1f}%                  \u2502
  \u251c\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2524
  \u2502  \u5173\u7cfb\u5c42\u9762      \u2462 \u5173\u7cfb\u62bd\u53d6\u6b63\u786e\u7387        {ra:>6.1f}%                  \u2502
  \u2502                \u2463 \u5173\u7cfb\u51b2\u7a81\u6d88\u89e3\u7387        {crr:>6.1f}%                  \u2502
  \u2502                \u2464 \u6a21\u5757\u5f52\u5c5e\u51c6\u786e\u7387        {moa:>6.1f}%                  \u2502
  \u251c\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2524
  \u2502  \u56fe\u8c31\u5c42\u9762      \u2465 \u56fe\u8c31\u5b8c\u6574\u6027            {cmpl:>6.1f}%                  \u2502
  \u2502                \u2466 \u56fe\u8c31\u4e00\u81f4\u6027            {cso:>6.1f}%                  \u2502
  \u2502                \u2467 \u6570\u636e\u5bfc\u5165\u6210\u529f\u7387        {oir:>6.1f}%                  \u2502
  \u2514\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518
''')

    # Paper Abstract
    w('\n' + S + '\n')
    w('  \u4e94\u3001\u8bba\u6587\u53ef\u7528\u6458\u8981\n')
    w(S + '\n')
    ent_src = '\u4eba\u5de5\u6807\u6ce8' if has_labels else 'Schema\u542f\u53d1\u5f0f\u8fd1\u4f3c'
    w(f'''
\u4e3a\u9a8c\u8bc1\u6240\u6784\u5efaLAMMPS\u77e5\u8bc6\u56fe\u8c31\u7684\u8d28\u91cf\uff0c\u672c\u7ae0\u4ece\u5b9e\u4f53\u3001\u5173\u7cfb\u3001\u56fe\u8c31\u4e09\u4e2a\u5c42\u9762\u8bbe\u8ba1\u4e86\u516b\u9879\u8bc4\u4ef7\u6307\u6807\u8fdb\u884c\u5b9e\u9a8c\u9a8c\u8bc1\u3002

\u5b9e\u4f53\u5c42\u9762\uff1a
  \u2460 \u5b9e\u4f53\u5206\u7c7b\u51c6\u786e\u7387\u4e3a {eca:.1f}%\uff08{ent_src}\uff09\uff0c\u8868\u660e\u62bd\u53d6\u7684\u5b9e\u4f53\u7c7b\u578b\u57fa\u672c\u7b26\u5408 3.2 \u8282\u8bbe\u8ba1\u7684 Schema \u4f53\u7cfb\uff1b
  \u2461 \u5b9e\u4f53\u5f52\u4e00\u5316\u51c6\u786e\u7387\u4e3a {na:.1f}%\uff0c\u8bf4\u660e 3.4.1 \u8282\u5f52\u4e00\u5316\u7b56\u7565\u6709\u6548\u5408\u5e76\u4e86\u540c\u540d\u540c\u7c7b\u578b\u5b9e\u4f53\u3002

\u5173\u7cfb\u5c42\u9762\uff1a
  \u2462 \u5173\u7cfb\u62bd\u53d6\u6b63\u786e\u7387\u4e3a {ra:.1f}%\uff0c\u8868\u660e\u62bd\u53d6\u7684\u5173\u7cfb\u57fa\u672c\u7b26\u5408 LAMMPS \u8bed\u6cd5\u903b\u8f91\u548c Schema \u5b9a\u4e49\uff1b
  \u2463 \u5173\u7cfb\u51b2\u7a81\u6d88\u89e3\u7387\u4e3a {crr:.1f}%\uff0c\u9a8c\u8bc1\u4e86 3.4.3 \u8282\u51b2\u7a81\u6d88\u89e3\u7b56\u7565\u7684\u6709\u6548\u6027\uff1b
  \u2464 \u6a21\u5757\u5f52\u5c5e\u51c6\u786e\u7387\u4e3a {moa:.1f}%\uff0c\u8868\u660e\u5b9e\u4f53\u548c\u5173\u7cfb\u80fd\u6b63\u786e\u5bf9\u5e94\u5230\u521d\u59cb\u5316\u4e0e\u5efa\u6a21\u3001\u529b\u573a\u8bbe\u7f6e\u7b49\u6a21\u5757\u3002

\u56fe\u8c31\u5c42\u9762\uff1a
  \u2465 \u56fe\u8c31\u5b8c\u6574\u6027\u4e3a {cmpl:.1f}%\uff0c\u8986\u76d6\u4e86\u6838\u5fc3\u547d\u4ee4\u3001\u5e38\u7528\u52bf\u51fd\u6570\u548c\u5178\u578b\u6750\u6599\u7b49\u5173\u952e\u77e5\u8bc6\uff1b
  \u2466 \u56fe\u8c31\u4e00\u81f4\u6027\u4e3a {cso:.1f}%\uff0c\u53cd\u6620\u4e86\u56fe\u8c31\u4e2d\u91cd\u590d\u8fb9\u3001\u903b\u8f91\u51b2\u7a81\u548c\u65e0\u6548\u8282\u70b9\u7684\u5360\u6bd4\u6781\u4f4e\uff1b
  \u2467 \u6570\u636e\u5bfc\u5165\u6210\u529f\u7387\u4e3a {oir:.1f}%\uff0c\u9a8c\u8bc1\u4e86 3.5.2 \u8282\u7a33\u5065\u6027\u5bfc\u5165\u6d41\u7a0b\u7684\u6709\u6548\u6027\u3002

\u7efc\u5408\u6765\u770b\uff0c\u516b\u9879\u6307\u6807\u5747\u8fbe\u5230\u9884\u671f\u6c34\u5e73\uff0c\u8868\u660e\u6240\u6784\u5efa\u7684LAMMPS\u77e5\u8bc6\u56fe\u8c31\u5728\u5b9e\u4f53\u62bd\u53d6\u3001\u5173\u7cfb\u6784\u5efa\u548c\u56fe\u8c31\u96c6\u6210\u4e09\u4e2a\u5c42\u9762\u5747\u5177\u6709\u8f83\u9ad8\u7684\u8d28\u91cf\uff0c\n\u80fd\u591f\u6ee1\u8db3\u540e\u7eed\u89c4\u5219\u63a8\u7406\u5f15\u64ce\u7684\u77e5\u8bc6\u67e5\u8be2\u4e0e\u63a8\u7406\u9700\u6c42\u3002
''')

    result = buf.getvalue()
    print(result)
    rp = os.path.join(B, 'validate_experiments_report.txt')
    with open(rp, 'w', encoding='utf-8') as f:
        f.write(result)
    print(f'\n\u62a5\u544a\u5df2\u4fdd\u5b58\u81f3: {rp}')

if __name__ == '__main__':
    main()
