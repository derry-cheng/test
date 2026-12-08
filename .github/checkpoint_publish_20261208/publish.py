"""Publish the explicitly authorized, byte-verified December 8 checkpoint.

The transfer URL is RSA-OAEP encrypted to this runner and never printed or
committed. The temporary key, envelope, workflow and import code are removed
from the resulting main-branch working tree. No research code is executed.
"""
from pathlib import Path, PurePosixPath
import ast, base64, csv, hashlib, io, json, os, shutil, subprocess, tarfile, time
import urllib.request, urllib.parse

PREFIX = 'ai_dc_dr_verification_tsg_complete'
TRANSFER = Path('.github/checkpoint_publish_20261208')
WORKFLOW = Path('.github/workflows/publish-checkpoint-20261208.yml')
BUNDLE_SHA = '19ad94959ff86af144f90fd376dd9cf400cb0347e99d4024baaf29d39cb27158'
BUNDLE_SIZE = 255400
MANIFEST = PREFIX + '/reports/revision_20261208/submission_manifest.json'
PRIVATE = Path(os.environ.get('RUNNER_TEMP', '/tmp')) / 'checkpoint-20261208-private.pem'

REPORT = '''# 2026-12-08 修订产物主分支提交记录

## 提交范围与版本边界

本次提交保存当前会话实际可恢复的17个原始交付文件：4份Python方法模块、8份CSV结果、2份可编辑PPT图稿、1份方法章节LaTeX源文及2份历史测试日志。逐文件原始路径、仓库路径、字节数、SHA-256、Git blob SHA及表格尺寸见 `submission_manifest.json`。所有交付文件保持原始字节。

代码、结果、报告分别保存在 `code/`、`results/revision_20261208/`、`reports/revision_20261208/`。本轮只恢复了部分论文源文件，因此方法稿与图稿单独保存在 `paper/revisions/revision_20261208/`；不混入2026年12月1日的旧论文编译入口，不将旧PDF标记成本轮完成稿。

## 实验结果状态

三份逐报价评分表分别包含2,340条输入迁移报价、1,170条预置数据报价以及1,170条原生交流控制重评分。原生交流表是对预置数据面板的另一控制策略评价，不能与前两表相加称为4,680个独立实验条件。预置数据是声明的实验条件。

配对统计表保留65日预测比较。新数组感知coherent的均值/尾部超额信用为0.140854/0.811812 kWh/日，信用重叠F1为0.619372；该结果尚未满足相应0.122688/0.384197 kWh风险预算。全面领先、F1高于0.9及TSG投稿就绪尚未建立。

同任务计量台账保留9,013条候选/边界记录及完整纳入排除信息。汇总中的完整节点作业和完整GPU作业分别为278和28；原始测量、身份匹配生成代码及设施反事实闭环未完整恢复。已发表虚拟链算例保存9行复现结果，其他最接近方法的完整匹配比较未完成。

## C1—C5及M1—M5待完成事项

C1：补齐最接近电力方法的匹配比较、交流成本下界与任务主问题的集成及业务增量验证。C2：完成封存的前向评价并建立真实样本外风险预算合规。C3：恢复计量生成链路、设施组件误差包络与事件反事实。C4：完成受限域见证保留后的全部面板重评分，建立由真实迁移和结算共同支撑的空间收益。C5：恢复完整规划输入和电气轨迹见证，封存事前承诺—时序AC—结算链路。

M1：补齐真实作者与单位。M2：完成最终PDF的图文与排版检查。M3：在新时序模型下统一32/64任务规模实验并封存运行时间统计。M4：恢复其余新版论文、结果宏和表格后完成通篇审校。M5：补齐最终合同策略的配对统计。不得将这些未完成项表述为已经验收。

## 检查与复现范围

此次发布检查包含文件哈希、4份Python源码的语法、8份CSV的行列结构和2份PPTX的ZIP完整性。没有重新运行数值实验或完整回归测试。

`final_tests.log`是上一轮运行的归档：205项通过、5条警告；`witness_closure_tests.log`是随后单独运行的3项通过记录。两者不能当作此次发布中执行的统一208项回归。

未恢复的依赖和实验材料逐项列于清单。特别是 `native_ac.py`引用的 `fast_ac.py`、`causal_ac.py`不在本次17个文件中；缺失测试源、实验入口和冻结台账不会以旧版或合成内容替代。上一轮所述约1.3 GB完整工作副本并未整体恢复，本次提交仅覆盖清单中的原始交付文件及提交说明。
'''
PAPER_REPORT = '''# December 8 recovered manuscript components

This directory preserves the recovered methodology chapter and two editable
PowerPoint figures from the December 8 working copy. It is a partial draft,
not a standalone compilable or submission-ready manuscript. The accompanying
main text, system model, experiments, bibliography, result macros, updated
tables and final PDF were not recovered for this publication.

The historical December 1 `paper/main.pdf` and its source bundle remain
unchanged. The historical 27.9% spatial-gain attribution was withdrawn; see
`reports/revision_20261203/README.md` and the December 8 checkpoint report.
Do not mix this methodology with the historical experiment tables as though
they formed an accepted final revision.
'''
ROOT_NOTICE = '''# Verifiable data-center demand-response contracts

## Current checkpoint: recovered December 8 revision

The main branch now preserves 17 recovered December 8 artifacts: four method
modules, eight result tables, two editable figures, one methodology chapter
and two archived test logs. Each original file is stored losslessly and listed
with a SHA-256 digest in the submission manifest.

**This is a partial research checkpoint, not a completed manuscript release.**
The complete experiment drivers, supporting AC modules, frozen inputs,
electrical witnesses, regression-test sources and final manuscript are not
all available. The December 1 manuscript bundle is retained unchanged;
December 8 draft components are separated to avoid mixing versions.

- [December 8 status and remaining C1-C5/M1-M5 work](ai_dc_dr_verification_tsg_complete/reports/revision_20261208/README.md)
- [Verified file manifest](ai_dc_dr_verification_tsg_complete/reports/revision_20261208/submission_manifest.json)
- [Recovered draft components](ai_dc_dr_verification_tsg_complete/paper/revisions/revision_20261208/README.md)

The archived 205-pass and 3-pass test logs are from prior runs; numerical
experiments and the complete test suite were not rerun for this publication.
All-metric superiority, F1 above 0.9 and TSG submission readiness are not claimed.

---

'''

def git(*args, capture=True):
    r = subprocess.run(['git', *args], check=True, text=True, capture_output=capture)
    return r.stdout.strip() if capture else ''

def sha(data):
    return hashlib.sha256(data).hexdigest()

def validate_and_write(data):
    if len(data) != BUNDLE_SIZE or sha(data) != BUNDLE_SHA:
        raise RuntimeError('Bundle size or SHA-256 mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:xz') as archive:
        members = archive.getmembers()
        if len(members) != 18 or len({m.name for m in members}) != 18:
            raise RuntimeError('Unexpected bundle inventory')
        manifest = json.loads(archive.extractfile(MANIFEST).read())
        records = manifest['preserved_files']
        expected = {PREFIX + '/' + r['path']: r for r in records}
        if len(records) != 17 or set(m.name for m in members) != set(expected) | {MANIFEST}:
            raise RuntimeError('Artifact inventory differs from verified manifest')
        checked = {}
        for member in members:
            path = PurePosixPath(member.name)
            if not member.isfile() or path.is_absolute() or '..' in path.parts or path.parts[0] != PREFIX:
                raise RuntimeError('Unsafe archive member')
            b = archive.extractfile(member).read()
            if member.name != MANIFEST:
                r = expected[member.name]
                blob = hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()
                if len(b) != r['bytes'] or sha(b) != r['sha256'] or blob != r['git_blob_sha']:
                    raise RuntimeError('Original artifact digest mismatch: ' + member.name)
                if member.name.endswith('.py'):
                    ast.parse(b, filename=member.name)
                if member.name.endswith('.csv'):
                    rows = list(csv.reader(io.StringIO(b.decode())))
                    if len(rows) - 1 != r['data_rows'] or any(len(row) != r['columns'] for row in rows):
                        raise RuntimeError('CSV shape mismatch: ' + member.name)
            checked[member.name] = b
    for name, b in checked.items():
        p = Path(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    report = Path(PREFIX) / 'reports/revision_20261208'
    (report / 'README.md').write_text(REPORT, encoding='utf-8')
    (Path(PREFIX) / 'paper/revisions/revision_20261208/README.md').write_text(PAPER_REPORT)
    root = Path('README.md')
    prior = root.read_text().replace('## Latest checkpoint:', '## Previous checkpoint:', 1)
    root.write_text(ROOT_NOTICE + prior, encoding='utf-8')
    for p, notice in [
        (Path(PREFIX) / 'README.md', '> Current checkpoint: see [December 8 publication status](reports/revision_20261208/README.md). This is a partial recovered checkpoint; see its manifest before rerunning.\n\n'),
        (Path(PREFIX) / 'paper/README.md', '> Recovered December 8 draft components are in [revisions/revision_20261208](revisions/revision_20261208/README.md). The historical PDF and source below remain unchanged.\n\n')]:
        if p.exists():
            p.write_text(notice + p.read_text(), encoding='utf-8')
    return manifest

def main():
    stage = git('rev-parse', 'HEAD')
    git('config', 'user.name', 'github-actions[bot]')
    git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    TRANSFER.mkdir(parents=True, exist_ok=True)
    public = TRANSFER / 'public-key.pem'
    subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt', 'rsa_keygen_bits:2048', '-out', str(PRIVATE)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    PRIVATE.chmod(0o600)
    subprocess.run(['openssl', 'pkey', '-in', str(PRIVATE), '-pubout', '-out', str(public)], check=True)
    git('add', str(public))
    git('commit', '-m', 'chore: initialize one-time encrypted checkpoint transfer')
    git('push', 'origin', 'HEAD:main', capture=False)
    print('PUBLIC_KEY_READY', flush=True)
    deadline = time.monotonic() + 1200
    envelope_path = str(TRANSFER / 'envelope.json')
    envelope = None
    while time.monotonic() < deadline:
        git('fetch', 'origin', 'main')
        r = subprocess.run(['git', 'show', 'origin/main:' + envelope_path], capture_output=True, text=True)
        if r.returncode == 0:
            envelope = json.loads(r.stdout)
            break
        time.sleep(5)
    if envelope is None:
        raise RuntimeError('Encrypted transfer envelope was not supplied')
    changes = set(git('diff', '--name-only', stage, 'origin/main').splitlines())
    if not changes <= {str(public), envelope_path}:
        raise RuntimeError('Main changed outside the transfer; refusing to overwrite concurrent edits')
    git('merge', '--ff-only', 'origin/main')
    if envelope['bundle_sha256'] != BUNDLE_SHA:
        raise RuntimeError('Envelope bundle identity differs')
    address = b''
    for chunk in envelope['rsa_oaep_sha256_chunks']:
        r = subprocess.run(['openssl', 'pkeyutl', '-decrypt', '-inkey', str(PRIVATE), '-pkeyopt', 'rsa_padding_mode:oaep', '-pkeyopt', 'rsa_oaep_md:sha256'], input=base64.b64decode(chunk, validate=True), capture_output=True, check=True)
        address += r.stdout
    url = address.decode()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != 'https' or not (parts.hostname or '').endswith('.oaiusercontent.com'):
        raise RuntimeError('Unexpected transfer host')
    try:
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read(BUNDLE_SIZE + 1)
    except Exception:
        raise RuntimeError('Authenticated bundle download failed') from None
    del url, address
    manifest = validate_and_write(data)
    shutil.rmtree(TRANSFER)
    WORKFLOW.unlink()
    git('add', '-A', 'README.md', PREFIX, str(TRANSFER), str(WORKFLOW))
    git('commit', '-m', 'research: publish recovered December 8 revision checkpoint and evidence',
        '-m', 'Preserve 17 original artifacts with verified byte digests: four method modules, eight result tables, two editable figures, one methodology chapter and two archived test logs. Keep historical manuscript inputs unchanged and isolate the partial revised draft. Document missing dependencies, incomplete final rescoring and the absence of a fresh full-suite run. Remove one-time transfer files and workflow.')
    git('push', 'origin', 'HEAD:main', capture=False)
    commit = git('rev-parse', 'HEAD')
    print('PUBLISHED_COMMIT=' + commit, flush=True)
    print('VERIFIED_ORIGINAL_FILES=' + str(len(manifest['preserved_files'])), flush=True)
    print('NUMERICAL_EXPERIMENTS_RERUN=false', flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
        f.write('Published commit `' + commit + '`. All 17 original artifacts verified by SHA-256 and Git blob SHA. No numerical experiments or full regression suite rerun. Temporary transfer files removed from main.\n')

if __name__ == '__main__':
    try:
        main()
    finally:
        PRIVATE.unlink(missing_ok=True)
