import datetime
import sys
import types

import pytest


def _load_translators_module():
    """Import js2py.translators, stubbing missing runtime deps if needed."""
    try:
        import js2py.translators as translators
        return translators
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
            src = f'def _wrapped({extra}):\n    return _orig({call_args})\n'
            exec(src, ns)
            wrapped = ns['_wrapped']
            wrapped.__name__ = func.__name__
            return wrapped

        inj.fix_js_args = fake_fix_js_args
        sys.modules['js2py.utils.injector'] = inj

    import js2py.translators as translators
    return translators


@pytest.fixture(scope='module')
def translators_mod():
    saved = dict(sys.modules)
    try:
        yield _load_translators_module()
    finally:
        for key in list(sys.modules):
            if key not in saved:
                del sys.modules[key]
        sys.modules.update(saved)


def test_translators_all_symbols_exist(translators_mod):
    for name in translators_mod.__all__:
        assert hasattr(translators_mod, name), f'Missing symbol in __all__: {name}'


def test_translators_star_import(translators_mod):
    namespace = {}
    exec('from js2py.translators import *', namespace)
    for name in translators_mod.__all__:
        assert name in namespace


def test_translators_exports_translate(translators_mod):
    assert hasattr(translators_mod, 'translate')
    assert callable(translators_mod.translate)
    assert translators_mod.translate is translators_mod.trasnlate
