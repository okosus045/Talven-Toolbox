# Talven Toolbox

[Русский README](README.md) · [Verification](QA.md)

One source-preserving monorepo for 182 existing Talven tools organized into 13 categories. Each imported module retains its original source, license, tests, documentation and tracked assets. It is not a single combined binary: the native C++17 catalog provides one entry point and the modules keep their independent toolchains.

```sh
make
./toolbox groups
./toolbox list data
./toolbox search csv
./toolbox info CsvRowNumberer
make check test
```

On Windows, compile from a Visual Studio Developer PowerShell:

```powershell
cl /std:c++17 /EHsc /O2 /utf-8 src\toolbox.cpp /Fe:toolbox.exe
.\toolbox.exe groups
.\tools\build-one.ps1 -Module CsvRowNumberer -Mode build
```

Each module can be built independently with its original dependencies. Linux helper: `tools/build-one.sh MODULE build|test`. No dependencies are automatically installed; Cargo uses locked offline mode. Original documentation is preserved in each module.

Verify the import using `python3 tools/verify_sources.py`: 182 modules and 3,005 tracked files were checked against Git object IDs and SHA-256. The catalog was compiled and tested on Linux; the 182 individual programs were not rebuilt as part of this migration.
