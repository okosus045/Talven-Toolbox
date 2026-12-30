"""Read-only Windows Core Audio MMDevice API, using ctypes (no COM package)."""
from __future__ import annotations

import ctypes as C
import uuid
from .core import Endpoint, Inventory, safe_label, virtual_hint, checkpoint

HRESULT = C.c_int32
DWORD = C.c_uint32


class GUID(C.Structure):
    _fields_ = [('Data1', C.c_uint32), ('Data2', C.c_uint16), ('Data3', C.c_uint16), ('Data4', C.c_ubyte * 8)]
    @classmethod
    def parse(cls, value: str):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)


class PROPERTYKEY(C.Structure):
    _fields_ = [('fmtid', GUID), ('pid', DWORD)]


class VariantValue(C.Union):
    _fields_ = [('ptr', C.c_void_p), ('padding', C.c_void_p * 2), ('number', C.c_int64)]


class PROPVARIANT(C.Structure):
    _fields_ = [('vt', C.c_uint16), ('r1', C.c_uint16), ('r2', C.c_uint16), ('r3', C.c_uint16), ('value', VariantValue)]


CLSID_ENUMERATOR = GUID.parse('bcde0395-e52f-467c-8e3d-c4579291692e')
IID_ENUMERATOR = GUID.parse('a95664d2-9614-4f35-a746-de8db63617e6')
KEY_FRIENDLY_NAME = PROPERTYKEY(GUID.parse('a45c254e-df1c-4efd-8020-67d146a850e0'),14)


def state_name(value: int) -> str:
    return {1:'active',2:'disabled',4:'not_present',8:'unplugged'}.get(value,'unknown')


def _method(obj, slot, result, *types):
    if not obj:
        raise ValueError('null COM pointer')
    table = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p))).contents
    return C.WINFUNCTYPE(result,C.c_void_p,*types)(table[slot])


def _release(obj):
    if obj:
        _method(obj,2,DWORD)(obj)


def _device_id(device, ole):
    address=C.c_void_p()
    result=_method(device,5,HRESULT,C.POINTER(C.c_void_p))(device,C.byref(address))
    try:
        if result<0 or not address: return None
        return C.wstring_at(address)
    finally:
        if address: ole.CoTaskMemFree(address)


def _friendly_name(device, ole):
    store=C.c_void_p()
    if _method(device,4,HRESULT,DWORD,C.POINTER(C.c_void_p))(device,0,C.byref(store))<0 or not store:
        return 'Unnamed endpoint'
    try:
        value=PROPVARIANT()
        try:
            hr=_method(store,5,HRESULT,C.POINTER(PROPERTYKEY),C.POINTER(PROPVARIANT))(store,C.byref(KEY_FRIENDLY_NAME),C.byref(value))
            if hr>=0 and value.vt in (8,31) and value.value.ptr:
                return safe_label(C.wstring_at(value.value.ptr))
            return 'Unnamed endpoint'
        finally: ole.PropVariantClear(C.byref(value))
    finally: _release(store)


def mmdevice_inventory(cancelled=lambda:False) -> Inventory:
    if not hasattr(C,'WinDLL'): raise RuntimeError('Windows only')
    ole=C.WinDLL('ole32')
    ole.CoInitializeEx.argtypes=[C.c_void_p,DWORD];ole.CoInitializeEx.restype=HRESULT
    ole.CoUninitialize.argtypes=[];ole.CoUninitialize.restype=None
    ole.CoCreateInstance.argtypes=[C.POINTER(GUID),C.c_void_p,DWORD,C.POINTER(GUID),C.POINTER(C.c_void_p)];ole.CoCreateInstance.restype=HRESULT
    ole.CoTaskMemFree.argtypes=[C.c_void_p];ole.CoTaskMemFree.restype=None
    ole.PropVariantClear.argtypes=[C.POINTER(PROPVARIANT)];ole.PropVariantClear.restype=HRESULT
    init=ole.CoInitializeEx(None,0)
    # May already be initialized STA; use that apartment, do not uninitialize it.
    if init<0 and init & 0xFFFFFFFF != 0x80010106: raise RuntimeError('COM init failed')
    enum=C.c_void_p(); result=[];warnings=[];complete=True
    try:
        hr=ole.CoCreateInstance(C.byref(CLSID_ENUMERATOR),None,1,C.byref(IID_ENUMERATOR),C.byref(enum))
        if hr<0 or not enum: raise RuntimeError('MMDevice unavailable')
        for code,flow in [(0,'render'),(1,'capture')]:
            checkpoint(cancelled)
            defaults={}
            for role,role_name in [(0,'console'),(1,'multimedia'),(2,'communications')]:
                checkpoint(cancelled)
                default=C.c_void_p()
                try:
                    hr=_method(enum,4,HRESULT,C.c_int,C.c_int,C.POINTER(C.c_void_p))(enum,code,role,C.byref(default))
                    if hr>=0 and default:
                        ident=_device_id(default,ole)
                        if ident: defaults.setdefault(ident,[]).append(role_name)
                        else: complete=False;warnings.append(flow+'_default_unknown')
                    elif hr & 0xFFFFFFFF != 0x80070490:
                        complete=False;warnings.append(flow+'_default_unknown')
                finally: _release(default)
            collection=C.c_void_p()
            try:
                hr=_method(enum,3,HRESULT,C.c_int,DWORD,C.POINTER(C.c_void_p))(enum,code,15,C.byref(collection))
                if hr<0 or not collection:complete=False;warnings.append(flow+'_query_failed');continue
                count=DWORD()
                if _method(collection,3,HRESULT,C.POINTER(DWORD))(collection,C.byref(count))<0:
                    complete=False;warnings.append(flow+'_query_failed');continue
                if count.value>4096: complete=False;warnings.append(flow+'_query_failed')
                seen=set()
                for i in range(min(count.value,4096)):
                    checkpoint(cancelled)
                    device=C.c_void_p()
                    try:
                        hr=_method(collection,4,HRESULT,DWORD,C.POINTER(C.c_void_p))(collection,i,C.byref(device))
                        if hr<0 or not device:complete=False;warnings.append(flow+'_query_failed');continue
                        ident=_device_id(device,ole)
                        if not ident:complete=False;warnings.append(flow+'_query_failed');continue
                        seen.add(ident)
                        name=_friendly_name(device,ole);state=DWORD()
                        hr=_method(device,6,HRESULT,C.POINTER(DWORD))(device,C.byref(state))
                        if hr<0:complete=False;state.value=0
                        result.append(Endpoint(ident,name,flow,state_name(state.value),tuple(defaults.get(ident,())),virtual_hint(name)))
                    finally:_release(device)
                if set(defaults)-seen:complete=False;warnings.append(flow+'_default_unknown')
            finally:_release(collection)
        return Inventory('windows-mmdevice',complete,tuple(result),tuple(dict.fromkeys(warnings)))
    finally:
        _release(enum)
        if init>=0:ole.CoUninitialize()
