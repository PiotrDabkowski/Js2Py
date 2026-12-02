import datetime
import sys
import types

import pytest


def _ensure_js2py_imports():
    """Import js2py.base and jsarraybuffer, stubbing missing deps if needed."""
    try:
        import js2py.base as base
        import js2py.constructors.jsarraybuffer as jsarraybuffer
        return base, jsarraybuffer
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
            ns = {'_orig': func}
            call_args = ', '.join(f'_a{i}' for i in range(code.co_argcount))
            src = (
                f'def _wrapped({extra}):\n'
                f'    _g = _orig.__globals__\n'
                f'    _had_args = "arguments" in _g\n'
                f'    _old_args = _g.get("arguments")\n'
                f'    _g["arguments"] = arguments\n'
                f'    try:\n'
                f'        return _orig({call_args})\n'
                f'    finally:\n'
                f'        if _had_args:\n'
                f'            _g["arguments"] = _old_args\n'
                f'        else:\n'
                f'            _g.pop("arguments", None)\n'
            )
            exec(src, ns)
            wrapped = ns['_wrapped']
            wrapped.__name__ = func.__name__
            return wrapped

        inj.fix_js_args = fake_fix_js_args
        sys.modules['js2py.utils.injector'] = inj

    import js2py.base as base
    import js2py.constructors.jsarraybuffer as jsarraybuffer
    return base, jsarraybuffer


@pytest.fixture(scope='module')
def js2py_mods():
    saved = dict(sys.modules)
    try:
        yield _ensure_js2py_imports()
    finally:
        for key in list(sys.modules):
            if key not in saved:
                del sys.modules[key]
        sys.modules.update(saved)


def test_arraybuffer_does_not_return_pyobjectwrapper(js2py_mods):
    base, jsarraybuffer = js2py_mods
    buf = jsarraybuffer.ArrayBuffer(base.Js(4))
    assert not isinstance(buf, base.PyObjectWrapper)
    assert isinstance(buf, base.PyJsArrayBuffer)
    assert buf.get('__class__').is_undefined()


def test_arraybuffer_non_number_does_not_return_pyobjectwrapper(js2py_mods):
    base, jsarraybuffer = js2py_mods
    buf = jsarraybuffer.ArrayBuffer(base.undefined)
    assert not isinstance(buf, base.PyObjectWrapper)
    assert isinstance(buf, base.PyJsArrayBuffer)


def test_py_wrap_bytearray_and_bytes_not_pyobjectwrapper(js2py_mods):
    base, _ = js2py_mods
    wrapped_ba = base.py_wrap(bytearray([1, 2, 3]))
    wrapped_b = base.py_wrap(b'abc')
    assert not isinstance(wrapped_ba, base.PyObjectWrapper)
    assert not isinstance(wrapped_b, base.PyObjectWrapper)
    assert isinstance(wrapped_ba, base.PyJsArrayBuffer)
    assert isinstance(wrapped_b, base.PyJsArrayBuffer)


def test_pyobjectwrapper_blocks_dunder_attributes(js2py_mods):
    base, _ = js2py_mods

    class Dummy:
        public_val = 42

    wrapper = base.PyObjectWrapper(Dummy())
    assert wrapper.get('public_val').value == 42
    assert wrapper.get('__class__').is_undefined()
    assert wrapper.get('__dict__').is_undefined()
    with pytest.raises(base.PyJsException):
        wrapper.put('__class__', base.Js(1))
    assert wrapper.delete('__class__') == base.false
