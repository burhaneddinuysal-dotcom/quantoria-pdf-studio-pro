"""Conservative publication preflight; never a substitute for legal review or WACK."""
from pathlib import Path
import argparse, ast, json, hashlib, os, sys, importlib.metadata as md

REQUIRED = ('dependency_license_review','privacy_review','ai_validation_or_excluded','full_test_suite','windows_ui_and_recovery','msix_purchase_trial_and_restore','wack','partner_center_identity_and_privacy_url')
def scan(root):
    excluded={'.venv','build','dist','__pycache__','tests','demo_paket','exports','.git'}
    files=[]; findings=[]
    def raise_walk_error(error):
        raise error
    for current, dirs, filenames in os.walk(root, onerror=raise_walk_error):
        dirs[:] = [name for name in dirs if name not in excluded and not name.startswith(('.venv','.quantoria'))]
        for filename in filenames:
            if not filename.endswith('.py'): continue
            p=Path(current)/filename
            rel=p.relative_to(root)
            try:
                tree=ast.parse(p.read_text(encoding='utf-8-sig'))
            except Exception as e:
                findings.append(str(rel)+': '+str(e)); continue
            for node in ast.walk(tree):
                module_names=[a.name.split('.')[0] for a in node.names] if isinstance(node,ast.Import) else [(node.module or '').split('.')[0]] if isinstance(node,ast.ImportFrom) else []
                if any(module in ('fitz','pymupdf','pdf2docx') for module in module_names):
                    files.append(str(rel)); break
    return sorted(set(files)), findings

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='.');p.add_argument('--release',action='store_true');a=p.parse_args();root=Path(a.root).resolve()
    imports,errors=scan(root)
    deps=[]
    for d in sorted(md.distributions(), key=lambda x: (x.metadata.get('Name') or '').lower()):
        deps.append({'name':d.metadata.get('Name'),'version':d.version,'license':d.metadata.get('License-Expression') or d.metadata.get('License') or 'UNVERIFIED'})
    try: ev=json.loads((root/'release_evidence.json').read_text(encoding='utf-8-sig'))
    except (OSError,ValueError): ev={}
    blocked=list(errors)
    for key in REQUIRED:
        item=ev.get(key,{})
        if not isinstance(item,dict) or item.get('status')!='pass' or not str(item.get('evidence','')).strip(): blocked.append('Kanıt eksik: '+key)
    if imports and ev.get('pymupdf_distribution_basis') != 'agpl_compliant_distribution':
        blocked.append('PyMuPDF/AGPL-3.0: kamuya açık kaynak kod deposu (--agpl-repo-url) ve LICENSE doğrulaması eksik.')
    report={'status':'BLOCKED' if blocked else 'MANUAL_EVIDENCE_PRESENT','agpl_related_imports':imports,'blockers':blocked,'installed_dependency_inventory':deps,'note':'Manual evidence is not independently validated by this script; inspect actual packaged dependencies, transitive licenses and evidence.'}
    (root/'release_gate_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Release status:',report['status']);print('\n'.join(blocked));print('Report: release_gate_report.json')
    return 1 if a.release and blocked else 0
if __name__=='__main__': sys.exit(main())
