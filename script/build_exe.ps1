<#
.SYNOPSIS
    PixOCR 一键打包脚本（PyInstaller）

.DESCRIPTION
    体积优化:
      1. 仅打包默认 OCR 模型 small（det+rec+cls 约 31MB），
         tiny / medium 可由用户自行放置到 exe 同级 models 目录
      2. 排除运行用不到的库：tkinter / setuptools / unittest 等，以及
         hf_xet（HF 下载自动回退普通 HTTP）、sqlite3、PIL._avif
         （AVIF 编解码 7.9MB）、PySide6.QtNetwork，合计约 18MB
      3. 打包后删除 Qt 冗余组件（软件 OpenGL / QML-Quick-虚拟键盘 /
         PDF 图像插件 / 非中文翻译 / 备用平台与无用图像格式插件）及
         Win7/8 兼容用的 api-ms-win-* 转发 DLL，合计约 46MB
      4. 默认目录模式而非 onefile：贴图工具常驻托盘，目录模式启动
         无需解压、OCR 子进程拉起更快；确需分发单文件用 -OneFile

    Python 解释器: 默认取「运行本脚本时所在命令行」的解释器，
    顺序为 已激活的 conda 环境(CONDA_PREFIX) → venv(VIRTUAL_ENV) → PATH 上的 python.exe

    版本号: 用 -Version 显式指定（如 1.1.0 / v1.1.0-beta.1），脚本写入
      pixocr/version.json（应用关于页读取的唯一来源）、生成 EXE 的版本资源，
      并据此命名产物目录 pixocr-win-x64-v<版本号>。留空则沿用 version.json
      现值并告警——正式发布务必显式传入，避免改了功能忘了升版。

    构建日期: version.json 的 date 字段由本脚本在每次打包时写入当天日期
      （关于页显示为 1.1.0 (build 2026-10-10)），无需手工维护；即使版本号
      未变也会刷新，因此每次打包后 version.json 都会有改动。

.EXAMPLE
    # 先激活环境再打包，自动使用该环境的 python

.EXAMPLE
    # 目录模式
    powershell -NoProfile -ExecutionPolicy Bypass -File script\build_exe.ps1
    # 或在powershell中运行
    .\script\build_exe.ps1

.EXAMPLE
    # 单文件 exe
    .\script\build_exe.ps1 -OneFile

.EXAMPLE
    # 只看会选中哪个解释器，不打包
    .\script\build_exe.ps1 -DryRun

.EXAMPLE
    # 显式指定解释器（也可传环境根目录）
    .\script\build_exe.ps1 -Python D:\py310\python.exe

.EXAMPLE
    # 指定版本号发布（写入 version.json + EXE 版本资源 + 产物目录名）
    .\script\build_exe.ps1 -Version 1.1.0
#>
param(
    # 打单文件 exe（启动需解压，首次 OCR 更慢，且无法执行 Qt 瘦身）
    [switch]$OneFile,
    # 带控制台窗口（调试用）
    [switch]$ConsoleMode,
    # 只探测并打印环境信息，不打包（用于确认 -Python / 激活环境是否选对）
    [switch]$DryRun,
    # 指定 Python 解释器（python.exe 或环境根目录）；留空则取当前命令行的解释器
    [string]$Python = '',
    # 应用版本号（1.1.0 / v1.1.0-beta.1）；留空则沿用 pixocr/version.json 现值并告警
    [string]$Version = ''
)

$ErrorActionPreference = 'Stop'

function Assert-ExitCode([int]$Code, [string]$Step) {
    if ($Code -ne 0) { throw "$Step 失败 (exit $Code)" }
}

# 以子进程向解释器取一行输出，失败返回 $null（临时放宽 EAP，避免 stderr 打断脚本）
function Invoke-PythonLine([string]$Exe, [string]$Code) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $Exe -c $Code 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        return ((($out | Select-Object -Last 1) | Out-String)).Trim()
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $prev
    }
}

# 环境目录 / 可执行文件 / py launcher shim → 统一的真实 python.exe 路径
function Resolve-Interpreter([string]$Path) {
    if (-not $Path) { return $null }
    $exe = $Path.Trim('"', ' ')
    if (Test-Path $exe -PathType Container) {
        $exe = @((Join-Path $exe 'python.exe'), (Join-Path $exe 'Scripts\python.exe')) |
               Where-Object { Test-Path $_ -PathType Leaf } | Select-Object -First 1
    }
    if (-not $exe -or -not (Test-Path $exe -PathType Leaf)) { return $null }
    if ($exe -match 'Microsoft[\\/]+WindowsApps') { return $null }  # 商店占位 stub，非真解释器
    # sys.executable 可穿透 venv 软链 / py.exe launcher，拿到真正干活的解释器
    $real = Invoke-PythonLine $exe 'import sys;print(sys.executable or "")'
    if ($real -and (Test-Path $real -PathType Leaf)) {
        try { return [System.IO.Path]::GetFullPath($real) } catch { return $real }
    }
    try { return [System.IO.Path]::GetFullPath($exe) } catch { return $exe }
}

# 在候选目录里定位 PySide6 命令行工具（conda 在 Scripts，venv 与 python.exe 同目录）
function Resolve-PyTool([string]$Name, [string[]]$Dirs) {
    foreach ($d in $Dirs) {
        if (-not $d) { continue }
        $p = Join-Path $d $Name
        if (Test-Path $p -PathType Leaf) { return $p }
    }
    return $null
}

function Test-PythonModule([string]$Exe, [string]$Module) {
    $out = Invoke-PythonLine $Exe "import importlib.util as u; print(u.find_spec('$Module') is not None)"
    return ($out -eq 'True')
}

# ---------- 版本号 ----------

# 读取 pixocr/version.json 里的现版本号；文件缺失/损坏返回 $null
function Get-CurrentVersion([string]$JsonPath) {
    if (-not (Test-Path $JsonPath -PathType Leaf)) { return $null }
    try {
        $obj = Get-Content $JsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($obj -and $obj.version) { return [string]$obj.version }
    } catch {
        return $null
    }
    return $null
}

# 归一化并校验版本号：剥掉可选的前导 v，要求 主.次.修订 三段齐全（可带预发布/构建后缀）。
# 严格校验是为了挡住 1.1 这类漏位写法——写进 version.json 后没有任何地方会报错。
function Resolve-VersionText([string]$Raw) {
    $v = $Raw.Trim()
    if ($v -match '^v') { $v = $v.Substring(1) }
    if ($v -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.\-]+)?(\+[0-9A-Za-z.\-]+)?$') {
        throw "版本号格式非法: '$Raw'（示例: 1.1.0 / v1.1.0 / 1.1.0-beta.1，需含主.次.修订三段）"
    }
    return $v
}

# 写 pixocr/version.json。用 UTF8Encoding($false) 显式无 BOM：PS 5.1 的
# Set-Content -Encoding UTF8 会加 BOM，git 会把整个文件标成已修改。
# $Date 为本次打包日期（yyyy-MM-dd），每次打包都会刷新。
function Write-VersionJson([string]$JsonPath, [string]$Version, [string]$Date) {
    $json = '{' + [Environment]::NewLine +
            '  "version": "' + $Version + '",' + [Environment]::NewLine +
            '  "date": "' + $Date + '"' + [Environment]::NewLine +
            '}'
    [IO.File]::WriteAllText($JsonPath, $json, (New-Object Text.UTF8Encoding($false)))
}

# 生成 PyInstaller 的 --version-file（Windows VERSIONINFO 资源），
# 让资源管理器「属性 → 详细信息」里 exe 显示真实版本，而不是默认的 0.0.0.0。
# 该文件是一段 VSVersionInfo(...) 表达式：PyInstaller 用 eval() 求值，
# 类名从其 versioninfo 模块的 globals 解析，因此括号层级与类名拼写都不能错。
function New-VersionInfoFile([string]$OutPath, [string]$Version, [string]$Copyright) {
    # 预发布后缀（如 -beta.1）只用于显示字符串；数值版本固定取前三段
    $core = ($Version -split '[-+]', 2)[0]
    $parts = $core.Split('.')
    # 先拼成单个字符串再插值：PowerShell 在 "$($arr[0])" 里对数组下标的解析
    # 不可靠，直接展开会把整个数组连同 [n] 索引一起写进文件
    $fileVer = "$([int]$parts[0]), $([int]$parts[1]), $([int]$parts[2]), 0"
    $block = @"
# -*- coding: utf-8 -*-
# 由 script/build_exe.ps1 依据 pixocr/version.json 自动生成，请勿手工编辑。
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=($fileVer),
    prodvers=($fileVer),
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          '080404B0',
          [StringStruct('CompanyName', 'PixOCR'),
           StringStruct('FileDescription', 'PixOCR'),
           StringStruct('FileVersion', '$Version'),
           StringStruct('InternalName', 'PixOCR'),
           StringStruct('LegalCopyright', '$Copyright'),
           StringStruct('OriginalFilename', 'PixOCR.exe'),
           StringStruct('ProductName', 'PixOCR'),
           StringStruct('ProductVersion', '$Version')])
      ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"@
    [IO.File]::WriteAllText($OutPath, $block, (New-Object Text.UTF8Encoding($false)))
}

try {
    # ---------- 选择解释器（优先当前命令行环境，可用 -Python 覆盖） ----------
    $Tries = [System.Collections.Generic.List[object]]::new()
    if ($Python) {
        # 显式指定时不再探测其他候选，失败直接报错，避免“静默换环境”
        $Tries.Add([pscustomobject]@{ Src = '-Python 参数'; Path = $Python; Strict = $true })
    }
    if ($env:CONDA_PREFIX) {
        $Tries.Add([pscustomobject]@{ Src = 'CONDA_PREFIX（已激活 conda 环境）'; Path = $env:CONDA_PREFIX; Strict = $false })
    }
    if ($env:VIRTUAL_ENV) {
        $Tries.Add([pscustomobject]@{ Src = 'VIRTUAL_ENV（已激活 venv）'; Path = $env:VIRTUAL_ENV; Strict = $false })
    }
    $PathPy = $null
    try {
        $PathPy = (Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue |
                   Select-Object -First 1).Source
    } catch { $PathPy = $null }
    if ($PathPy) { $Tries.Add([pscustomobject]@{ Src = 'PATH 上的 python.exe'; Path = $PathPy; Strict = $false }) }
    if ($Tries.Count -eq 0) {
        throw '当前命令行未找到 Python（CONDA_PREFIX / VIRTUAL_ENV / PATH 均为空），请先 conda activate 或用 -Python 指定'
    }

    $Chosen = $null; $ChosenSrc = $null; $FirstExists = $null
    foreach ($t in $Tries) {
        $cand = Resolve-Interpreter $t.Path
        if (-not $cand) {
            if ($t.Strict) { throw "-Python 指定的解释器不存在或无法运行: $($t.Path)" }
            continue
        }
        if (-not $FirstExists) { $FirstExists = "$cand [$($t.Src)]" }
        # 打包要用的 PySide6 必须在所选解释器里，否则跳过它继续探测下一个
        if (Test-PythonModule $cand 'PySide6') {
            $Chosen = $cand; $ChosenSrc = $t.Src; break
        }
        if ($t.Strict) { throw "-Python 指定的解释器未安装 PySide6: $cand" }
        Write-Host "[WARN] $cand（$($t.Src)）未安装 PySide6，跳过" -ForegroundColor Yellow
    }
    if (-not $Chosen) {
        if ($FirstExists) {
            throw "当前命令行的 Python 均缺少 PySide6（已尝试: $FirstExists 等），请激活正确环境或用 -Python 指定"
        }
        throw "当前命令行的 Python 均不可用（已尝试: $($Tries.Path -join ' | ')），请激活正确环境或用 -Python 指定"
    }
    $Python = $Chosen
    Write-Host "[INFO] Python: $Python ($ChosenSrc, $((Invoke-PythonLine $Python 'import sys;print(sys.version.split()[0])')))" -ForegroundColor Cyan

    # ---------- 定位环境 ----------
    $Root   = Split-Path -Parent $PSScriptRoot      # 仓库根目录（脚本位于 script\ 下）
    $PyRoot = Split-Path -Parent $Python            # python.exe 所在目录
    # venv 下 python.exe 与 pyside6-rcc.exe 同在 <env>\Scripts；conda 环境下
    # python.exe 在 <env>\、工具在 <env>\Scripts，用 pyvenv.cfg 区分两者
    $PyCfg = @((Join-Path $PyRoot 'pyvenv.cfg'),
               (Join-Path (Split-Path -Parent $PyRoot) 'pyvenv.cfg')) |
             Where-Object { Test-Path $_ -PathType Leaf } | Select-Object -First 1
    if ($PyCfg) {
        $PyScripts = $PyRoot
    } else {
        $PyScripts = Join-Path $PyRoot 'Scripts'
    }
    # conda 环境的 Library\bin 里有 ffi.dll 等被 Python 扩展依赖的 DLL，不在 PATH 里
    # 时 PyInstaller 收集不到，打包后会出现 _ctypes 加载失败；venv 场景要额外把
    # pyvenv.cfg 里 home（宿主环境）的 Library\bin 也带上
    $LibDirs = [System.Collections.Generic.List[string]]::new()
    $LibDirs.Add($PyRoot)
    $LibDirs.Add((Join-Path $PyRoot 'Library\bin'))
    $HostHome = $null
    if ($PyCfg) {
        $m = Select-String -Path $PyCfg -Pattern '^\s*home\s*=\s*(.+?)\s*$' |
             Select-Object -First 1
        if ($m) {
            $HostHome = $m.Matches[0].Groups[1].Value.Trim('"')
        }
        if ($HostHome -and (Test-Path $HostHome -PathType Container)) {
            $LibDirs.Add((Join-Path $HostHome 'Library\bin'))
            $LibDirs.Add((Join-Path (Split-Path -Parent $HostHome) 'Library\bin'))
        } else {
            $HostHome = $null
        }
    }
    $LibDirs.Add($PyScripts)
    $Prepend = @($LibDirs | Where-Object { Test-Path $_ -PathType Container } | Select-Object -Unique)
    $env:PATH = (($Prepend + $env:PATH) -join ';')

    # PySide6 工具的候选目录：venv 开了 system-site-packages 时，包在宿主环境里，
    # 工具也只会装到宿主环境的 Scripts
    $ToolDirs = [System.Collections.Generic.List[string]]::new()
    foreach ($d in @($PyScripts, $PyRoot, $HostHome,
                     $(if ($HostHome) { Join-Path $HostHome 'Scripts' }))) {
        if ($d -and -not $ToolDirs.Contains($d)) { $ToolDirs.Add($d) }
    }

    # 实际用于打包的 ffi DLL：conda 用 ffi.dll，其余环境可能只有 ffi-N.dll
    $FfiDll = $null
    foreach ($d in $Prepend) {
        if (-not (Test-Path $d -PathType Container)) { continue }
        $hit = @(Get-ChildItem $d -Filter 'ffi.dll' -File -ErrorAction SilentlyContinue)
        if (-not $hit) { $hit = @(Get-ChildItem $d -Filter 'ffi-*.dll' -File -ErrorAction SilentlyContinue) }
        if (-not $hit) { $hit = @(Get-ChildItem $d -Filter 'libffi*.dll' -File -ErrorAction SilentlyContinue) }
        if ($hit) { $FfiDll = $hit[0].FullName; break }
    }

    # ---------- PyInstaller 预检（不再自动 pip install，避免往环境里静默装包） ----------
    $PyiVer = Invoke-PythonLine $Python 'import PyInstaller;print(PyInstaller.__version__)'
    if (-not $PyiVer) {
        throw "所选 Python 未安装 PyInstaller: $Python`n      请先手动执行: `"$Python`" -m pip install pyinstaller"
    }
    Write-Host "[INFO] PyInstaller $PyiVer ($Python)" -ForegroundColor Cyan

    # ---------- 版本号（先纯计算，保证 -DryRun 不改动工作树） ----------
    $VersionJson = Join-Path $Root 'pixocr\version.json'
    $OldVersion = Get-CurrentVersion $VersionJson
    # 打包日期取本次执行的本地日期，每次打包都会刷新 version.json 的 date
    $BuildDate = Get-Date -Format 'yyyy-MM-dd'
    if ($Version) {
        $Version = Resolve-VersionText $Version
        $VersionSrc = '-Version 参数'
        if ($OldVersion -and $OldVersion -ne $Version) {
            Write-Host "[INFO] 版本号: $OldVersion -> $Version" -ForegroundColor Cyan
        } elseif ($OldVersion -eq $Version) {
            Write-Host "[WARN] 版本号未变化（$Version），确认是否忘记升版；构建日期仍会刷新为 $BuildDate" -ForegroundColor Yellow
        } else {
            Write-Host "[INFO] 版本号: $Version（version.json 此前不可读，将新建）" -ForegroundColor Cyan
        }
    } else {
        if (-not $OldVersion) {
            throw "无法读取版本号：$VersionJson 缺失或格式不对，请用 -Version 1.0.0 显式指定"
        }
        $Version = $OldVersion
        $VersionSrc = 'version.json（未传 -Version）'
        Write-Host "[WARN] 未指定 -Version，沿用 $Version；若本次要发布请显式传入（如 -Version 1.1.0）" -ForegroundColor Yellow
    }

    # 产物目录/文件名带上版本号，多个版本可并存于 dist\
    $DistName = "pixocr-win-x64-v$Version"

    if ($DryRun) {
        Write-Host "[INFO] 仓库根目录: $Root"
        Write-Host "[INFO] 版本号: $Version（来源: $VersionSrc）"
        Write-Host "[INFO] 构建日期: $BuildDate（打包时写入 version.json）"
        Write-Host "[INFO] 产物名: $DistName"
        Write-Host "[INFO] pyside6-rcc: $(Resolve-PyTool 'pyside6-rcc.exe' $ToolDirs)"
        Write-Host "[INFO] pyside6-lrelease: $(Resolve-PyTool 'pyside6-lrelease.exe' $ToolDirs)"
        Write-Host "[INFO] 工具搜索目录: $($ToolDirs -join ' | ')"
        Write-Host "[INFO] ffi DLL: $(if ($FfiDll) { $FfiDll } else { '未找到（非 conda 环境正常）' })"
        Write-Host '[OK] 环境探测通过（-DryRun 未执行打包）' -ForegroundColor Green
        exit 0
    }

    # 默认随包模型取自 oxocr 本地缓存（~/.oxocr/models，OXOCR_MODEL_DIR 可覆盖）
    $OxocrDir = $env:OXOCR_MODEL_DIR
    if (-not $OxocrDir) { $OxocrDir = Join-Path $HOME '.oxocr\models' }
    $SrcRapid = Join-Path $OxocrDir 'rapid-ocr'
    $DetSmall = Join-Path $SrcRapid 'PP-OCRv6\det\PP-OCRv6_det_small.onnx'
    if (-not (Test-Path $DetSmall)) {
        throw "缺少 OCR 模型: $DetSmall`n请先在应用「设置 → OCR模型」下载默认模型，或设置 OXOCR_MODEL_DIR 指向 oxocr 模型目录"
    }

    $BuildDir = Join-Path $Root 'build'
    New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

    # ---------- 写入版本号与构建日期并复核（-DryRun 已在上面退出，不改动工作树） ----------
    Write-Host "[INFO] 写入版本 $Version / 构建日期 $BuildDate -> pixocr\version.json" -ForegroundColor Cyan
    Write-VersionJson $VersionJson $Version $BuildDate
    # 复核：写进去的值必须能被读回来，否则后续关于页会显示旧版本
    $Written = Get-CurrentVersion $VersionJson
    if ($Written -ne $Version) {
        throw "版本号写入复核失败：期望 $Version，实际读到 '$Written'（$VersionJson）"
    }
    if ($OldVersion -ne $Version) {
        Write-Host "[INFO] 版本号已变更（$OldVersion -> $Version），请提交 pixocr/version.json" -ForegroundColor Cyan
    }

    # ---------- 生成 EXE 版本资源（--version-file，纯生成物，落 build/ 不入库） ----------
    $VersionInfo = Join-Path $BuildDir 'version_info.txt'
    New-VersionInfoFile $VersionInfo $Version 'PixOCR. Licensed under the Apache License, Version 2.0.'
    Write-Host "[INFO] 生成 EXE 版本资源: $VersionInfo" -ForegroundColor Cyan

    # ---------- 编译 Qt 资源（resources_rc.py 不入库，须先生成） ----------
    # venv / conda 的工具目录差异由 Resolve-PyTool 统一处理
    $Rcc        = Resolve-PyTool 'pyside6-rcc.exe' $ToolDirs
    $ResourceRc = Join-Path $Root 'pixocr\resources_rc.py'
    if ($Rcc) {
        Write-Host "[INFO] pyside6-rcc 编译图标资源 ($Rcc) ..." -ForegroundColor Cyan
        & $Rcc (Join-Path $Root 'pixocr\resources.qrc') -o $ResourceRc
        Assert-ExitCode $LASTEXITCODE 'pyside6-rcc'
    } elseif (Test-Path $ResourceRc) {
        Write-Host '[WARN] 未找到 pyside6-rcc.exe，沿用已有 pixocr\resources_rc.py' -ForegroundColor Yellow
    } else {
        throw "缺少 pyside6-rcc.exe（已搜索: $($ToolDirs -join '、')）且无 pixocr\resources_rc.py"
    }

    # ---------- 编译翻译 .qm（.qm 不入库，缺失时用 lrelease 生成） ----------
    $Lrelease = Resolve-PyTool 'pyside6-lrelease.exe' $ToolDirs
    foreach ($Lang in 'zh_CN', 'en_US') {
        $Qm = Join-Path $Root "pixocr\i18n\$Lang.qm"
        if (-not (Test-Path $Qm)) {
            if (-not $Lrelease) {
                throw "缺少翻译文件 $Qm 且未找到 pyside6-lrelease.exe（已搜索: $($ToolDirs -join '、')）"
            }
            Write-Host "[INFO] pyside6-lrelease 生成 $Lang.qm ..." -ForegroundColor Cyan
            & $Lrelease (Join-Path $Root "pixocr\i18n\$Lang.ts") -qm $Qm
            Assert-ExitCode $LASTEXITCODE "pyside6-lrelease $Lang"
        }
        if (-not (Test-Path $Qm)) { throw "翻译文件生成失败: $Qm" }
    }

    # ---------- exe 图标（由 logo.svg 生成，失败仅警告不阻塞） ----------
    $IcoPath = Join-Path $BuildDir 'PixOCR.ico'
    $SvgPath = Join-Path $Root 'pixocr\resources\icon\logo.svg'
    if (Test-Path $SvgPath) {
        & $Python -c "import sys; from PySide6.QtGui import QGuiApplication, QIcon; app = QGuiApplication(sys.argv); ok = QIcon(sys.argv[1]).pixmap(256, 256).save(sys.argv[2], 'ICO'); sys.exit(0 if ok else 1)" $SvgPath $IcoPath *> $null
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[WARN] exe 图标生成失败，将使用默认图标' -ForegroundColor Yellow
        }
    }

    # ---------- 组装 PyInstaller 参数 ----------
    $Pyi = [System.Collections.Generic.List[string]]::new()
    $Pyi.Add('--noconfirm')
    $Pyi.Add('--clean')
    $Pyi.Add('--name'); $Pyi.Add('PixOCR')
    if ($OneFile)     { $Pyi.Add('--onefile') }  else { $Pyi.Add('--onedir') }
    if ($ConsoleMode) { $Pyi.Add('--console') }  else { $Pyi.Add('--windowed') }
    if (Test-Path $IcoPath) { $Pyi.Add("--icon=$IcoPath") }
    # 让资源管理器「属性 → 详细信息」显示真实版本，而非默认的 0.0.0.0
    $Pyi.Add("--version-file=$VersionInfo")
    $Pyi.Add("--distpath=$(Join-Path $Root 'dist')")
    $Pyi.Add("--workpath=$(Join-Path $BuildDir 'pyinstaller')")
    $Pyi.Add("--specpath=$BuildDir")
    # oxocr（pip 安装）：模型实现经注册表动态导入（importlib），子进程后端经
    # --oxocr-worker 自举导入，config_data 纠错表为包内数据；pynput 后端模块经
    # importlib 动态导入，静态分析均收集不到，须显式声明
    $Pyi.Add('--collect-submodules=oxocr')
    $Pyi.Add('--collect-data=oxocr')
    $Pyi.Add('--hidden-import=oxocr.runtime.worker')
    $Pyi.Add('--hidden-import=pynput.keyboard._win32')
    $Pyi.Add('--hidden-import=pynput.mouse._win32')
    $Pyi.Add('--hidden-import=pynput._util.win32')
    $Pyi.Add('--collect-submodules=comtypes')
    # _ctypes.pyd 依赖 conda 的 ffi.dll（Library\bin 下），必须显式打入
    if ($FfiDll) {
        $Pyi.Add("--add-binary=$FfiDll;.")
    } else {
        Write-Host '[WARN] 未找到 ffi DLL（非 conda 环境一般由 Python 自带），若运行报 _ctypes 加载失败请检查' -ForegroundColor Yellow
    }
    # 体积相关排除（均验证过运行时安全）:
    #   hf_xet — HF Xet 存储加速器（9.1MB）。huggingface_hub 的全部 Xet 路径
    #     经 is_xet_available()（查 importlib.metadata）门控，包内无其元数据
    #     即返回 False，自动回退普通 HTTP 下载，功能无损
    #   sqlite3 — 全链路无运行时引用（filelock 仅在 TYPE_CHECKING 下引用它，
    #     实际使用 SoftFileLock/FileLock），省 1.8MB
    #   PIL._avif — Pillow 的 AVIF 编解码器（7.9MB）。AvifImagePlugin 以
    #     try/except ImportError 优雅降级，缺失仅不支持 AVIF 格式；应用保存
    #     只出 PNG/JPEG/BMP（PNG 内置于 QtGui），不会遇到 AVIF
    #   PySide6.QtNetwork — 应用不用 Qt 网络（翻译走 requests）。PySide6
    #     __init__ 里唯一的 import 在 openssl 目录存在时才执行且包 try/except，
    #     打包产物无该目录；Qt6Core/Gui/Widgets 二进制不依赖 Qt6Network.dll
    # 可选: PIL._imagingft / PIL._imagingcms（约 2.5MB）只有 oxocr.visual
    #   结果可视化用到，应用未调用；如需启用追加到下面列表即可
    foreach ($Mod in 'tkinter', 'setuptools', 'pip', 'wheel', 'pkg_resources',
                     'pydoc_data', 'unittest', 'lib2to3', 'xmlrpc',
                     'cv2', 'opencv_python',
                     'hf_xet', 'sqlite3', 'PIL._avif', 'PySide6.QtNetwork') {
        $Pyi.Add("--exclude-module=$Mod")
    }

    # ---------- 需打包的数据文件（翻译、版本号；oxocr 数据由 --collect-data 收集） ----------
    $Datas = @(
        @{ Src = Join-Path $Root 'pixocr\i18n\zh_CN.qm';                    Dst = 'pixocr/i18n' }
        @{ Src = Join-Path $Root 'pixocr\i18n\en_US.qm';                    Dst = 'pixocr/i18n' }
        # 与 pixocr\version.json 同级入包，__init__.py 用 __file__ 相对定位
        @{ Src = $VersionJson;                                          Dst = 'pixocr' }
    )
    foreach ($D in $Datas) {
        if (-not (Test-Path $D.Src)) { throw "缺少数据文件: $($D.Src)" }
        $Pyi.Add("--add-data=$($D.Src);$($D.Dst)")
    }

    # ---------- 清理旧产物（文件被占用时等待重试） ----------
    $DistPyi = Join-Path $Root 'dist\PixOCR'                  # PyInstaller 原始输出
    # 产物名带版本号，历史版本的目录会堆积，按通配符一并清理
    $DistFinal = Join-Path $Root "dist\$DistName"          # 本次要写的发布目录
    $StaleDirs = @(
        Get-ChildItem (Join-Path $Root 'dist') -Filter 'pixocr-win-x64-v*' -Directory -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty FullName
    )
    foreach ($Old in @($DistPyi) + $StaleDirs) {
        for ($i = 1; $i -le 6 -and (Test-Path $Old); $i++) {
            Remove-Item $Old -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-Path $Old) {
                Write-Host "[INFO] $Old 被占用，第 $i/6 次重试 ..." -ForegroundColor Cyan
                Start-Sleep -Seconds 3
            }
        }
        if (Test-Path $Old) { throw "$Old 被占用无法删除（杀毒/索引服务可能瞬时锁定），请稍后重试" }
    }
    # 同理清理历史版本的单文件 exe
    foreach ($OldExe in @(Get-ChildItem (Join-Path $Root 'dist') -Filter 'pixocr-win-x64-v*.exe' -File -ErrorAction SilentlyContinue)) {
        Remove-Item $OldExe.FullName -Force -ErrorAction SilentlyContinue
    }

    # ---------- 打包 ----------
    Write-Host '[INFO] 开始打包（约 3~10 分钟）...' -ForegroundColor Cyan
    & $Python -m PyInstaller @Pyi (Join-Path $Root 'pixocr\main.py')
    Assert-ExitCode $LASTEXITCODE 'PyInstaller'

    # ---------- 复制 OCR 模型到 exe 同级 models 目录 ----------
    if (-not $OneFile) {
        $DistModels = Join-Path $Root 'dist\PixOCR\models'
        New-Item -ItemType Directory -Force -Path "$DistModels\rapid-ocr\PP-OCRv6\det" | Out-Null
        New-Item -ItemType Directory -Force -Path "$DistModels\rapid-ocr\PP-OCRv6\rec" | Out-Null
        New-Item -ItemType Directory -Force -Path "$DistModels\rapid-ocr\PP-OCR-cls" | Out-Null
        Copy-Item (Join-Path $SrcRapid 'PP-OCRv6\det\PP-OCRv6_det_small.onnx')          "$DistModels\rapid-ocr\PP-OCRv6\det\"
        Copy-Item (Join-Path $SrcRapid 'PP-OCRv6\rec\PP-OCRv6_rec_small.onnx')          "$DistModels\rapid-ocr\PP-OCRv6\rec\"
        Copy-Item (Join-Path $SrcRapid 'PP-OCR-cls\ch_ppocr_mobile_v2.0_cls_mobile.onnx') "$DistModels\rapid-ocr\PP-OCR-cls\"
        Write-Host '[INFO] OCR 模型已复制到 dist\PixOCR\models（oxocr 布局）' -ForegroundColor Cyan
    }

    # ---------- 打包后瘦身（仅目录模式有效；onefile 无法清理） ----------
    # 如打包后运行异常，可逐段注释下面 b/c/d/e/f/g 段排查
    if (-not $OneFile) {
        $Qt = Join-Path $Root 'dist\PixOCR\_internal\PySide6'
        # a) Qt 自带翻译仅保留中文（系统对话框用）
        Get-ChildItem (Join-Path $Qt 'translations') -Filter '*.qm' -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notmatch 'zh_CN' } |
            Remove-Item -Force -ErrorAction SilentlyContinue
        # b) 删除软件 OpenGL 渲染器（约 20MB；Win10+ 由 ANGLE/D3D11 兜底）
        Remove-Item (Join-Path $Qt 'opengl32sw.dll') -Force -ErrorAction SilentlyContinue
        # c) 删除 QML/Quick/虚拟键盘（纯 Widgets 应用用不到，约 16MB）
        Remove-Item (Join-Path $Qt 'plugins\platforminputcontexts') -Recurse -Force -ErrorAction SilentlyContinue
        foreach ($Dll in 'Qt6Quick', 'Qt6Qml', 'Qt6QmlMeta', 'Qt6QmlModels',
                         'Qt6QmlWorkerScript', 'Qt6OpenGL', 'Qt6VirtualKeyboard') {
            Remove-Item (Join-Path $Qt "$Dll.dll") -Force -ErrorAction SilentlyContinue
        }
        # d) 删除 PDF 图像格式插件及其依赖（约 5MB；应用不读 PDF）
        Remove-Item (Join-Path $Qt 'plugins\imageformats\qpdf.dll') -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'Qt6Pdf.dll') -Force -ErrorAction SilentlyContinue
        # e) 删除备用平台/触摸插件与无用图像格式插件（约 2.8MB）:
        #    qdirect2d 为备用渲染后端（qwindows 兜底），qminimal/qoffscreen
        #    供 headless 测试，qtuiotouch 供触摸设备；icns/tga/wbmp 为
        #    macOS/古董格式，tiff/webp 仅打开此类文件才需要，应用不会遇到
        Remove-Item (Join-Path $Qt 'plugins\platforms\qdirect2d.dll')  -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'plugins\platforms\qminimal.dll')   -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'plugins\platforms\qoffscreen.dll') -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'plugins\generic') -Recurse -Force -ErrorAction SilentlyContinue
        foreach ($Fmt in 'qicns', 'qtga', 'qwbmp', 'qtiff', 'qwebp') {
            Remove-Item (Join-Path $Qt "plugins\imageformats\$Fmt.dll") -Force -ErrorAction SilentlyContinue
        }
        # f) 删除 Qt 网络组件（约 2.5MB；QtNetwork 已排除，正常不会被打进
        #    来，此处兜底防止 PyInstaller hook 行为变化。Qt6Core/Gui/Widgets/
        #    Svg 及 pyside6.abi3 均不二进制依赖 Qt6Network.dll，删除安全）
        Remove-Item (Join-Path $Qt 'plugins\tls') -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'plugins\networkinformation') -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item (Join-Path $Qt 'Qt6Network.dll') -Force -ErrorAction SilentlyContinue
        # g) 删除 Win7/8 兼容用的 CRT 转发 DLL（约 1MB；Qt6 本就要求 Win10+，
        #    Win10+ 系统自带这些 api-ms-* 转发器）
        Get-ChildItem (Join-Path $Root 'dist\PixOCR\_internal') -Filter 'api-ms-win-*.dll' -File -ErrorAction SilentlyContinue |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }

    # ---------- 复制 README（中英文）和 LICENSE ----------
    $DocsToCopy = @('README.md', 'README_EN.md', 'LICENSE')
    $DistDocsDir = if ($OneFile) { Split-Path $DistPyi } else { $DistPyi }
    foreach ($Doc in $DocsToCopy) {
        $SrcDoc = Join-Path $Root $Doc
        if (Test-Path $SrcDoc) {
            Copy-Item $SrcDoc (Join-Path $DistDocsDir $Doc) -Force
            Write-Host "[INFO] 已复制 $Doc 到 $DistDocsDir" -ForegroundColor Cyan
        }
    }

    # ---------- 重命名为最终发布目录名（带版本号） ----------
    if ($OneFile) {
        $Out = Join-Path $Root "dist\$DistName.exe"
        Rename-Item (Join-Path $Root 'dist\PixOCR.exe') "$DistName.exe" -Force
    } else {
        Rename-Item $DistPyi $DistName -Force
        $Out = $DistFinal
    }

    # ---------- 结果 ----------
    $Size = (Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum
    Write-Host ("体积: {0:N1} MB" -f ($Size / 1MB))
    Write-Host "[OK] 打包完成: $Out (v$Version)" -ForegroundColor Green
    exit 0
} catch {
    Write-Host "[ERROR] $_" -ForegroundColor Red
    exit 1
}
