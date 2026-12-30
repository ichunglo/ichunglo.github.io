"""Conservative intervention-level experimental-arm eligibility."""
import re

def norm(value):
    return re.sub(r'[^a-z0-9]+', '', (value or '').casefold())

def intervention_eligible(study, source_name, drug_names, normalize_drug):
    """Return a documented qualifying arm, or an explicit reason for exclusion.

    Matching a single-drug experimental arm still cannot prove first development,
    exclude unrecorded background drugs, or validate all registry identities.
    """
    module = study.get('protocolSection', {}).get('armsInterventionsModule', {})
    arms = module.get('armGroups') or []
    interventions = module.get('interventions') or []
    source = norm(source_name)
    names = {norm(normalize_drug(n)) for n in drug_names if len(norm(normalize_drug(n))) >= 4}
    if not source or not names:
        return None, 'missing identity'
    matches = []
    for intervention in interventions:
        if intervention.get('type') not in ('DRUG', 'BIOLOGICAL'):
            continue
        aliases = [intervention.get('name', '')] + (intervention.get('otherNames') or [])
        if source in {norm(a) for a in aliases} and names.intersection(norm(normalize_drug(a)) for a in aliases):
            matches.append(intervention)
    if len(matches) != 1:
        return None, 'missing or ambiguous drug identity'
    selected = matches[0]
    selected_name = norm(selected.get('name'))
    named_labels = set(selected.get('armGroupLabels') or [])
    linked = []
    for arm in arms:
        declared = {norm(re.sub(r'^[^:]+:\s*', '', x)) for x in (arm.get('interventionNames') or [])}
        if arm.get('label') in named_labels or selected_name in declared:
            linked.append(arm)
    if not linked:
        return None, 'no arm link'
    if any(arm.get('type') != 'EXPERIMENTAL' for arm in linked):
        return None, 'comparator, mixed, or untyped arms'
    for arm in linked:
        label = arm.get('label', '')
        drug_interventions = []
        for other in interventions:
            if other.get('type') not in ('DRUG', 'BIOLOGICAL'):
                continue
            listed = {norm(re.sub(r'^[^:]+:\s*', '', x)) for x in (arm.get('interventionNames') or [])}
            if label in (other.get('armGroupLabels') or []) or norm(other.get('name')) in listed:
                drug_interventions.append(other)
        text = ' '.join([label, arm.get('description', ''), selected.get('description', '')]).casefold()
        if len(drug_interventions) != 1:
            continue
        if re.search(r'\b(placebo|comparator|standard of care|usual care|background therapy|background treatment|conditioning regimen|conditioning regime|combination therapy|combination with|co-administered|concomitant treatment)\b|\s\+\s', text):
            continue
        return {'arm_label': label, 'intervention_name': selected.get('name', ''),
                'arm_type': 'EXPERIMENTAL'}, 'eligible'
    return None, 'combination or supportive context'
