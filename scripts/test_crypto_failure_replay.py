from pathlib import Path
import ast,hashlib,json,shutil,subprocess,sys,tempfile
# Exercise a different upstream full-file digest without weakening anchor checks.
root=Path(sys.argv[1]).resolve()
recipe=Path(__file__).resolve().parent
script=recipe/"prepare_crypto_failure.py"
marker=Path("bootable/recovery/.op6xt-legacy-pie-stage.json")
state=json.loads((root/marker).read_text())
targets=("system/vold/Decrypt.cpp","system/security/keystore2/src/legacy_migrator.rs")
sha=lambda s:hashlib.sha256(s.encode()).hexdigest()
calls=[]
for node in ast.parse(script.read_text()).body:
 if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=="replace":
  rel,old,new=map(ast.literal_eval,node.value.args)
  if rel in targets:calls.append((rel,old,new))
assert calls
with tempfile.TemporaryDirectory(prefix="op6xt-crypto-replay-variant-") as tmp:
 t=Path(tmp);ledger=dict(state)
 for rel in ledger:
  p=t/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(root/rel,p)
 expected={}
 for rel in targets:
  final=(t/rel).read_text()
  s=final
  for path,old,new in reversed(calls):
   if path!=rel:continue
   assert s.count(new)==1,(rel,new[:80],s.count(new))
   s=s.replace(new,old,1)
  # Valid unrelated source variation, not covered by the fixed historical hashes.
  comment="// OP6xT regression: alternate upstream source digest\n"
  (t/rel).write_text(comment+s,newline="\n");ledger[rel]=sha(comment+s)
  expected[rel]=comment+final
 (t/marker).write_text(json.dumps(ledger,indent=2)+"\n")
 def run():return subprocess.run([sys.executable,str(script),str(t)],capture_output=True,text=True)
 first=run()
 assert first.returncode==0,first.stderr
 for rel,s in expected.items():assert (t/rel).read_text()==s,rel
 def snapshot():
  return {str(p.relative_to(t)):hashlib.sha256(p.read_bytes()).hexdigest() for p in t.rglob("*") if p.is_file()}
 a=snapshot();second=run()
 assert second.returncode==0,second.stderr
 assert snapshot()==a,"Repeated stage changed files"
 # Receipt integrity independently enforced even if someone changes the general ledger.
 rel=targets[0];p=t/rel;p.write_text(p.read_text()+"\n// changed after stage\n",newline="\n")
 ledger=json.loads((t/marker).read_text());ledger[rel]=sha(p.read_text())
 (t/marker).write_text(json.dumps(ledger,indent=2)+"\n")
 bad=run()
 assert bad.returncode!=0 and "Crypto failure stage output changed" in bad.stderr,bad.stderr
print("CRYPTO_FAILURE_REPLAY_VARIANT_PASS: fresh stage, repeat, changed-output rejection")