"""pyghidra helper: python3 tools/gh.py script.py -> runs script with prog, flat, A(), decomp(addr), refs_to(addr)."""
import os, sys
os.environ.setdefault('GHIDRA_INSTALL_DIR', '/opt/homebrew/Cellar/ghidra/12.1.4/libexec')
import pyghidra
pyghidra.start()
from ghidra.base.project import GhidraProject
from java.io import File
from ghidra.program.model.lang import LanguageID
from ghidra.program.util import DefaultLanguageService
from ghidra.program.flatapi import FlatProgramAPI
from ghidra.app.decompiler import DecompInterface

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJ = HERE + '/ghidra'
BASE, ENTRY = 0x80020000, 0x800b835c
if not os.path.exists(PROJ + '/kuro.gpr'):
    os.makedirs(PROJ, exist_ok=True)
    proj = GhidraProject.createProject(PROJ, 'kuro', False)
    lang = DefaultLanguageService.getLanguageService().getLanguage(LanguageID('MIPS:LE:32:default'))
    prog = proj.importProgram(File(HERE + '/exe.raw'), lang, lang.getDefaultCompilerSpec())
    sp = prog.getAddressFactory().getDefaultAddressSpace()
    size = prog.getMemory().getBlocks()[0].getSize()
    tx = prog.startTransaction('setup')
    prog.setImageBase(sp.getAddress(BASE), True)
    b = prog.getMemory().getBlocks()[0]; b.setWrite(True); b.setExecute(True)
    prog.getMemory().createUninitializedBlock('ram_lo', sp.getAddress(0x80000000), BASE - 0x80000000, False)
    prog.getMemory().createUninitializedBlock('ram_hi', sp.getAddress(BASE + size), 0x80200000 - BASE - size, False)
    flat = FlatProgramAPI(prog)
    flat.disassemble(sp.getAddress(ENTRY)); flat.createFunction(sp.getAddress(ENTRY), 'entry')
    prog.endTransaction(tx, True)
    proj.analyze(prog)
    proj.saveAs(prog, '/', 'exe.raw', True)
else:
    proj = GhidraProject.openProject(PROJ, 'kuro', False)
    prog = proj.openProgram('/', 'exe.raw', False)

flat = FlatProgramAPI(prog)
sp = prog.getAddressFactory().getDefaultAddressSpace()
A = lambda x: sp.getAddress(x)
_d = DecompInterface(); _d.openProgram(prog)

def func(x):
    return flat.getFunctionContaining(A(x))

def decomp(x):
    f = func(x) if isinstance(x, int) else x
    if f is None:
        return f'no function at {x:#x}'
    r = _d.decompileFunction(f, 60, None)
    return r.getDecompiledFunction().getC() if r.decompileCompleted() else 'FAIL'

def refs_to(x):
    return [(r.getFromAddress(), flat.getFunctionContaining(r.getFromAddress())) for r in flat.getReferencesTo(A(x))]

def tx(fn):
    t = prog.startTransaction('edit'); fn(); prog.endTransaction(t, True)

exec(open(sys.argv[1]).read())
proj.save(prog); proj.close()
