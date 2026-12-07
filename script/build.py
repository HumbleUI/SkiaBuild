#! /usr/bin/env python3

import common, os, re, subprocess, sys

# LLVM bundled with Visual Studio always matches its STL headers,
# standalone LLVM can lag behind and fail with STL1000
def windows_clang_win(machine):
  vswhere = os.path.join(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'), 'Microsoft Visual Studio/Installer/vswhere.exe')
  vs_dir = subprocess.check_output([vswhere, '-latest', '-products', '*',
                                    '-requires', 'Microsoft.VisualStudio.Component.VC.Llvm.Clang',
                                    '-property', 'installationPath'], text=True).strip()
  if not vs_dir:
    raise Exception('Visual Studio with "C++ Clang tools for Windows" component not found')
  llvm_arch = {'x64': 'x64', 'arm64': 'ARM64'}[machine]
  return os.path.join(vs_dir, 'VC/Tools/Llvm', llvm_arch).replace('\\', '/')

def main():
  os.chdir(f'{common.basedir}/skia')

  build_type = common.build_type()
  machine = common.machine()
  system = common.system()
  ndk = common.ndk()

  if build_type == 'Debug':
    args = ['is_debug=true']
  else:
    args = ['is_official_build=true']

  args += [
    'target_cpu="' + machine + '"',
    'skia_use_system_expat=false',
    'skia_use_system_libjpeg_turbo=false',
    'skia_use_system_libpng=false',
    'skia_use_system_libwebp=false',
    'skia_use_system_zlib=false',
    # 'skia_use_sfntly=false',
    'skia_use_freetype=true',
    # 'skia_use_harfbuzz=true',
    'skia_use_system_harfbuzz=false',
    'skia_pdf_subset_harfbuzz=true',
    # 'skia_use_icu=true',
    'skia_use_system_icu=false',
    # PartitionAlloc is on by default for clang since m149. Where supported it
    # builds an allocator shim that overrides malloc, and it needs headers
    # that are not in the archive
    'skia_use_partition_alloc=false',
    # 'skia_enable_skshaper=true',
    # 'skia_enable_svg=true',
    'skia_enable_skottie=true'
  ]

  if 'macos' == system:
    args += [
      'skia_use_system_freetype2=false',
      # 'skia_enable_gpu=true',
      'skia_use_metal=true',
      'skia_use_vulkan=true',
      'extra_cflags_cc=["-frtti", "-stdlib=libc++"]'
    ]
    if 'x64' == machine:
      args += ['extra_cflags=["-mmacosx-version-min=10.13"]']
  elif 'linux' == system:
    args += [
      # Bundled, not system: system FreeType >= 2.13 changed COLRv1 struct
      # layouts without a soname bump https://github.com/HumbleUI/SkiaBuild/issues/19
      'skia_use_system_freetype2=false',
      # 'skia_enable_gpu=true',
      'extra_cflags_cc=["-frtti"]',
      'skia_use_egl=true',
      'skia_use_vulkan=true',
    ]

    if (machine == 'arm64') and (machine != common.native_machine()):
      args += [
        'cc="clang --target=aarch64-linux-gnu"',
        'cxx="clang++ --target=aarch64-linux-gnu"',
        'extra_cflags=["-I/usr/aarch64-linux-gnu/include"]'
      ]
    else:
      args += [
        'cc="clang"',
        'cxx="clang++"',
      ]

  elif 'windows' == system:
    args += [
      'skia_use_system_freetype2=false',
      # 'skia_use_angle=true',
      'skia_use_direct3d=true',
      'extra_cflags=["-DSK_FONT_HOST_USE_SYSTEM_SETTINGS"]',
      'skia_use_vulkan=true',
      'clang_win="' + windows_clang_win(machine) + '"',
    ]
  elif 'android' == system:  
    args += [  
        'skia_use_system_freetype2=false',  
        'ndk="' + ndk + '"',  
        'target_os="android"',  
        'skia_use_android_framework=false',  
        'skia_enable_android_utils=true',  
        'skia_use_freetype=true',  
        'skia_use_system_freetype2=false',  
        'skia_use_system_libjpeg_turbo=false',  
        'skia_use_system_libpng=false',  
        'skia_use_system_libwebp=false',  
        'skia_use_system_zlib=false',  
        'skia_use_system_icu=false',  
        'skia_use_expat=true',  
        'skia_use_libjpeg_turbo_encode=true',  
        'skia_use_libjpeg_turbo_decode=true',  
        'skia_use_libpng_encode=true',  
        'skia_use_libpng_decode=true',  
        'skia_use_libwebp_encode=true',  
        'skia_use_libwebp_decode=true',  
        'skia_use_zlib=true',  
        'skia_use_icu=true',  
        'skia_enable_fontmgr_android=true',  
        'skia_enable_skottie=true',  
        'skia_enable_svg=true',  
        'skia_enable_pdf=false',  
        'skia_enable_gpu=true',  
        'skia_use_vulkan=true'  
    ]  
      
    # Android ABI specific settings  
    if machine == 'arm64':  
        args += [  
            'target_cpu="arm64"',  
            'android_abi="arm64-v8a"'  
        ]  
    elif machine == 'x64':  
        args += [  
            'target_cpu="x64"',  
            'android_abi="x86_64"'  
        ]  
      
    # Android API level  
    args += ['android_sdk_api=33']

  # Generate build instructions
  out = os.path.join('out', build_type + '-' + machine)
  gn = 'gn.exe' if 'windows' == system else 'gn'
  subprocess.check_call([os.path.join('bin', gn), 'gen', out, '--args=' + ' '.join(args)])

  # Compile
  ninja = 'ninja.exe' if 'windows' == system else 'ninja'
  subprocess.check_call([os.path.join('third_party/ninja', ninja), '-C', out, 'skia', 'modules'])

  # Extract all unique defines from ninja commands
  ninja_commands = subprocess.check_output([os.path.join('third_party/ninja', ninja), '-C', out, '-t', 'commands'], text=True)
  defines = {}
  for match in re.finditer(r'-D([^ =]+)(?:=(\S+))?', ninja_commands):
    defines[match.group(1)] = match.group(2)
  with open(os.path.join(out, 'defines.cmake'), 'w') as f:
    f.write('add_definitions(\n')
    for key, value in sorted(defines.items()):
      if value is None:
        f.write('  -D' + key + '\n')
      else:
        f.write('  -D' + key + '=' + value.replace('\\', '') + '\n')
    f.write(')\n')

  return 0

if __name__ == '__main__':
  sys.exit(main())
