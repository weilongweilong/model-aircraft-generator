<img src="assets/Model-Aircraft-Generator-Icon-256.png" align="right" width="86" alt="Model Aircraft Generator">

# Model Aircraft Generator

**Autodesk Fusion 固定翼航模生成器 · Bilingual Fusion add-in for RC aircraft**  
**5.0.0** · Eric/王工下班啦 · Windows / macOS

输入主翼的七项参数，在 Autodesk Fusion 中生成常规布局航模。可以用经验公式补齐其余尺寸，也可以手动指定机身、尾翼、舱盖和舵面尺寸。

Build a conventional fixed-wing RC model in Autodesk Fusion from seven wing inputs. Use the built-in sizing formulas or set individual dimensions for the fuselage, tail, hatch and control surfaces.

**[下载插件 · Download ZIP](https://github.com/weilongweilong/model-aircraft-generator/raw/refs/heads/main/Model-Aircraft-Generator.zip)**　·　[使用说明 · User guide](docs/使用说明.md)　·　[1400 mm 示例 · Fusion example](examples/Model-Aircraft-1400.f3d)

![1400 mm 上单翼航模 · High-wing example](assets/Model-Aircraft-1400.png)

## 功能 · Features

| 中文 | English |
|---|---|
| 内置 50 种翼型，支持 Selig 和 Lednicer 格式的 DAT 文件 | Choose from 50 airfoils or import Selig and Lednicer DAT files. |
| 支持上、中、下单翼，主翼及尾翼采用多截面圆梢 | Choose high, mid or low wing placement with rounded wing and tail tips. |
| 机头至主翼根部后缘抽壳，独立曲线舱盖 | Shell the fuselage back to the wing root trailing edge and create a separate curved hatch. |
| 12 个独立封闭实体，中英文命名，包括五片舵面 | Generate 12 individually named solids, including five control surfaces. |
| 28 个可编辑经验系数，支持预览和参数化更新 | Edit 28 sizing coefficients, preview the result and rebuild the model. |
| 显示翼面积、平均气动弦、展弦比、机身长度及估算焦点 | Review wing area, mean aerodynamic chord, aspect ratio, fuselage length and the estimated neutral point. |

## 快速安装 · Quick start

1. 下载并解压 [Model-Aircraft-Generator.zip](Model-Aircraft-Generator.zip)，保留完整的 `Model Aircraft Generator` 文件夹。  
   Extract the ZIP and keep the entire `Model Aircraft Generator` folder together.
2. 在 Fusion 按 **Shift + S**，添加现有附加模块，选择上述文件夹，运行 **Model Aircraft Generator**。  
   Press **Shift + S** in Fusion, add the existing folder under **Scripts and Add-Ins**, then run **Model Aircraft Generator**.
3. 在启用设计历史记录的零件或混合设计中，选择 **设计 → 实体 → 创建 → Model Aircraft Generator**，用默认值预览。  
   Open a part or hybrid design with design history enabled. Choose **Design → Solid → Create → Model Aircraft Generator** and select **Preview**.

![参数面板 · Parameter panel](assets/参数面板.png)

[经验公式 · Coefficients](assets/经验公式.png)　·　[电器舱纵剖面 · Bay section](assets/电器舱纵剖面.png)　·　[曲线舱盖 · Hatch](assets/曲线舱盖.png)　·　[翼尖 · Wingtip](assets/翼尖细节.png)

## 使用提示 · Design notes

重新生成会替换航模时间轴组，请先保存手工修改。焦点是概念设计估算值。实机装入设备后，请另行测量重心，并在制作前预留装配间隙。

Rebuilding replaces the aircraft timeline group. Save any manual edits first. The neutral point is an estimate. Check the center of gravity with the equipment installed and allow for assembly clearances before fabrication.

## 翼型数据 · Airfoil data

[数据来源 · Profile sources](Model%20Aircraft%20Generator/翼型来源.md)　·　[AeroSandbox 许可原文 · Third-party license](Model%20Aircraft%20Generator/AeroSandbox-LICENSE.txt)
