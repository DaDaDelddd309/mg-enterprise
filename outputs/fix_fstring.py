import re
path = r'D:\MG_MGX\mg\w121_125_prod_deploy.py'
content = open(path, encoding='utf-8').read()
# 直接定位 -p 行
old = '-p \'{{"spec":{{"selector":{{"version":"$NEW"}}}}}\''
new = '-p \'{{{{"spec":{{{{"selector":{{{{"version":"$NEW"}}}}}}}}\''
# 不对, 让我用 str.replace 简单粗暴
# 找 -p ... 结尾 }}}}}
# 实际pattern: '}}}}}' (5 个 } 末尾) 在 1172 行
content = content.replace("}}}}}", "}}}}}}")
open(path, 'w', encoding='utf-8').write(content)
print('done')