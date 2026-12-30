"""Windows desktop launcher, requiring Python and Pillow."""
if __name__ == '__main__':
    try:
        from colorvisionpreview_gui import launch
        launch()
    except ImportError as exc:
        from tkinter import Tk,messagebox
        root=Tk();root.withdraw();messagebox.showerror('ColorVisionPreview',f'Could not start: {exc}\nInstall requirements.txt first.');root.destroy()
