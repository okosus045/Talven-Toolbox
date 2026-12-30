"""Read-only Windows display enumeration via documented User32 and Shcore APIs."""
from __future__ import annotations


def collect():
    import ctypes as c
    from ctypes import wintypes as w
    import os
    if os.name!='nt':raise OSError('Windows display APIs unavailable on this platform.')
    # Windows display DEVMODE union members, with exact documented layout.
    class DEVMODEW(c.Structure):
        _fields_=[('dmDeviceName',w.WCHAR*32),('dmSpecVersion',w.WORD),('dmDriverVersion',w.WORD),
                  ('dmSize',w.WORD),('dmDriverExtra',w.WORD),('dmFields',w.DWORD),('dmPosition',w.POINT),
                  ('dmDisplayOrientation',w.DWORD),('dmDisplayFixedOutput',w.DWORD),
                  ('dmColor',c.c_short),('dmDuplex',c.c_short),('dmYResolution',c.c_short),('dmTTOption',c.c_short),('dmCollate',c.c_short),
                  ('dmFormName',w.WCHAR*32),('dmLogPixels',w.WORD),('dmBitsPerPel',w.DWORD),('dmPelsWidth',w.DWORD),('dmPelsHeight',w.DWORD),
                  ('dmDisplayFlags',w.DWORD),('dmDisplayFrequency',w.DWORD),('dmICMMethod',w.DWORD),('dmICMIntent',w.DWORD),('dmMediaType',w.DWORD),
                  ('dmDitherType',w.DWORD),('dmReserved1',w.DWORD),('dmReserved2',w.DWORD),('dmPanningWidth',w.DWORD),('dmPanningHeight',w.DWORD)]
    class MONITORINFOEXW(c.Structure):
        _fields_=[('cbSize',w.DWORD),('rcMonitor',w.RECT),('rcWork',w.RECT),('dwFlags',w.DWORD),('szDevice',w.WCHAR*32)]
    # Fail closed if unexpected ABI rather than sending an incorrect buffer to Windows.
    if c.sizeof(DEVMODEW)!=220 or c.sizeof(MONITORINFOEXW)!=104:raise OSError('Unexpected Windows display structure layout.')
    user=c.WinDLL('user32',use_last_error=True)
    user.GetMonitorInfoW.argtypes=[w.HANDLE,c.POINTER(MONITORINFOEXW)];user.GetMonitorInfoW.restype=w.BOOL
    user.EnumDisplaySettingsW.argtypes=[w.LPCWSTR,w.DWORD,c.POINTER(DEVMODEW)];user.EnumDisplaySettingsW.restype=w.BOOL
    callback_type=c.WINFUNCTYPE(w.BOOL,w.HANDLE,w.HDC,c.POINTER(w.RECT),w.LPARAM)
    user.EnumDisplayMonitors.argtypes=[w.HDC,c.POINTER(w.RECT),callback_type,w.LPARAM];user.EnumDisplayMonitors.restype=w.BOOL
    try:
        scale_api=c.WinDLL('shcore').GetScaleFactorForMonitor;scale_api.argtypes=[w.HANDLE,c.POINTER(c.c_int)];scale_api.restype=w.LONG
    except (OSError,AttributeError):scale_api=None
    rows=[];notes=[]
    def mode(device,index):
        dm=DEVMODEW();dm.dmSize=c.sizeof(dm);dm.dmDriverExtra=0
        if not user.EnumDisplaySettingsW(device,index,c.byref(dm)):return None
        if not dm.dmPelsWidth or not dm.dmPelsHeight:return None
        # Driver frequencies 0 or 1 mean default, not measurable refresh.
        freq=int(dm.dmDisplayFrequency) if int(dm.dmDisplayFrequency)>1 else None
        return {'width':int(dm.dmPelsWidth),'height':int(dm.dmPelsHeight),'refresh_hz':freq,
                'interlaced':bool(dm.dmDisplayFlags&2) if dm.dmFields&0x200000 else None,
                'reported_bits_per_pixel':int(dm.dmBitsPerPel) if dm.dmBitsPerPel else None}
    @callback_type
    def on_monitor(handle,dc,rect,param):
        try:
            if len(rows)>=64:notes.append('Monitor enumeration limit reached.');return False
            info=MONITORINFOEXW();info.cbSize=c.sizeof(info)
            if not user.GetMonitorInfoW(handle,c.byref(info)):
                notes.append('A monitor handle could not be queried.');return True
            device=info.szDevice
            current=mode(device,0xffffffff);scale=None
            if scale_api is not None:
                value=c.c_int(0)
                if scale_api(handle,c.byref(value))==0 and 50<=value.value<=500:scale=value.value
            # Only driver-advertised modes. No mode setting, probing pixels, or stress testing.
            modes=[];unique=set()
            for i in range(512):
                item=mode(device,i)
                if item is None:break
                key=(item['width'],item['height'],item['refresh_hz'],item['interlaced'],item['reported_bits_per_pixel'])
                if key not in unique:unique.add(key);modes.append(item)
            else:notes.append('A monitor mode list was limited to 512 entries.')
            geometry={'x':int(info.rcMonitor.left),'y':int(info.rcMonitor.top),'width':int(info.rcMonitor.right-info.rcMonitor.left),'height':int(info.rcMonitor.bottom-info.rcMonitor.top)}
            # Never collect DeviceID/DeviceKey, serials, EDID registry data, or model free-text.
            rows.append({'label':f'Desktop display {len(rows)+1}','source':'Windows User32/Shcore','status':'desktop monitor',
                         'primary':bool(info.dwFlags&1),'current_mode':current,'desktop_geometry':geometry,
                         'scale_percent':scale,'scale_evidence':'GetScaleFactorForMonitor reported preferred scale' if scale is not None else None,
                         'physical_size_mm':None,'advertised_modes':modes})
            return True
        except Exception:
            notes.append('One Windows display query failed; data may be incomplete.')
            return True
    ok=user.EnumDisplayMonitors(None,None,on_monitor,0)
    if not ok:notes.append('Windows monitor enumeration ended early or failed.')
    notes.append('Windows desktop/session monitors may be virtual, remote, duplicated or mirrored. Desktop numbering may differ from Settings.')
    notes.append('Refresh values are driver-reported configuration (integer Hz), not measured panel timing. Scaling is OS-reported preferred scale, not physical DPI.')
    return rows,notes
