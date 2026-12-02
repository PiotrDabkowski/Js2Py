import datetime
import math
import sys
import types

import pytest


def _load_math_modules():
    """Import jsmath modules, stubbing missing runtime deps if needed."""
    try:
        import js2py.base as base
        import js2py.constructors.jsmath as jsmath
        import js2py.internals.constructors.jsmath as internals_jsmath
        return base, jsmath, internals_jsmath
    except Exception:
        pass

    if 'six' not in sys.modules:
        six = types.ModuleType('six')
        six.PY3 = True
        six.PY2 = False
        six.iteritems = lambda d: d.items()
        six.itervalues = lambda d: d.values()
        six.string_types = (str,)
        six.integer_types = (int,)
        six.text_type = str
        six.binary_type = bytes
        six.unichr = chr
        six.get_function_code = lambda f: f.__code__
        six.get_function_globals = lambda f: f.__globals__
        six.get_function_closure = lambda f: f.__closure__
        sys.modules['six'] = six

    if 'pyjsparser' not in sys.modules:
        pyjsparser = types.ModuleType('pyjsparser')
        pyjsparser.__path__ = []
        pyjsparser.PyJsParser = type(
            'PyJsParser', (),
            {'_interpret_regexp': lambda self, reg, flags: reg.strip('/')})
        pyjsparser.parse = lambda code: {}
        pyjsparser_parser = types.ModuleType('pyjsparser.parser')
        pyjsparser_parser.ENABLE_PYIMPORT = True
        pyjsparser.parser = pyjsparser_parser
        pyjsparser_data = types.ModuleType('pyjsparser.pyjsparserdata')
        pyjsparser_data.JsSyntaxError = type('JsSyntaxError', (Exception,), {})
        sys.modules['pyjsparser'] = pyjsparser
        sys.modules['pyjsparser.parser'] = pyjsparser_parser
        sys.modules['pyjsparser.pyjsparserdata'] = pyjsparser_data

    if 'tzlocal' not in sys.modules:
        tzlocal = types.ModuleType('tzlocal')
        tzlocal.get_localzone = lambda: datetime.timezone.utc
        sys.modules['tzlocal'] = tzlocal

    if 'js2py.utils.injector' not in sys.modules:
        inj = types.ModuleType('js2py.utils.injector')

        def fake_fix_js_args(func):
            code = func.__code__
            fargs = code.co_varnames[code.co_argcount - 2:code.co_argcount]
            if fargs == ('this', 'arguments') or fargs == ('arguments', 'var'):
                return func
            arg_names = ', '.join(f'_a{i}' for i in range(code.co_argcount))
            extra = (
                'this, arguments'
                if not arg_names
                else f'{arg_names}, this, arguments'
            )
            call_args = ', '.join(f'_a{i}' for i in range(code.co_argcount))
            ns = {'_orig': func}
            src = (
                f'def _wrapped({extra}):\n'
                f'    return _orig({call_args})\n'
            )
            exec(src, ns)
            wrapped = ns['_wrapped']
            wrapped.__name__ = func.__name__
            return wrapped

        inj.fix_js_args = fake_fix_js_args
        sys.modules['js2py.utils.injector'] = inj

    import js2py.base as base
    import js2py.constructors.jsmath as jsmath
    import js2py.internals.constructors.jsmath as internals_jsmath
    return base, jsmath, internals_jsmath


@pytest.fixture(scope='module')
def math_mods():
    saved = dict(sys.modules)
    try:
        yield _load_math_modules()
    finally:
        for key in list(sys.modules):
            if key not in saved:
                del sys.modules[key]
        sys.modules.update(saved)


@pytest.mark.parametrize(
    'val,expected',
    [
        (0.5, 1.0),
        (52.5, 53.0),
        (2.5, 3.0),
        (0.49999999999999994, 0.0),
        (-0.5, -0.0),
        (-1.5, -1.0),
        (-2.5, -2.0),
        (-0.5000000000000001, -1.0),
        (float(2**52 + 1), float(2**52 + 1)),
    ],
)
def test_math_round_half_towards_positive_infinity(math_mods, val, expected):
    base, jsmath, internals_jsmath = math_mods
    res = jsmath.Math.get('round')(base.Js(val)).value
    assert res == expected

    ires = internals_jsmath.MathFunctions.round(None, (val,))
    assert ires == expected
    if expected == 0.0:
        assert math.copysign(1.0, ires) == math.copysign(1.0, expected)


def test_math_round_special_values(math_mods):
    base, jsmath, internals_jsmath = math_mods
    assert math.isnan(jsmath.Math.get('round')(base.NaN).value)
    assert jsmath.Math.get('round')(base.Infinity).value == float('inf')
    assert jsmath.Math.get('round')(-base.Infinity).value == float('-inf')

    assert math.isnan(internals_jsmath.MathFunctions.round(None, (float('nan'),)))
    assert internals_jsmath.MathFunctions.round(None, (float('inf'),)) == float('inf')
    assert (
        internals_jsmath.MathFunctions.round(None, (float('-inf'),))
        == float('-inf')
    )
    assert internals_jsmath.MathFunctions.round(None, ('52.5',)) == 53.0
