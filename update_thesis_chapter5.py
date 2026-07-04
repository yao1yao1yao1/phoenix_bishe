#!/usr/bin/env python3
"""Rewrite chapter 5 of the thesis docx and insert chapter-5 figures."""

from __future__ import annotations

import copy
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parent
DOCX_PATH = ROOT / "Documents" / "bishe" / "周瑶毕业设计论文.docx"
BACKUP_PATH = ROOT / "Documents" / "bishe" / "周瑶毕业设计论文_20260502_before_ch5_rewrite.docx"
IMG_DIR = ROOT / "Documents" / "bishe" / "visualizations_ch5" / "png"


NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}

W = "{%s}" % NS["w"]
R = "{%s}" % NS["r"]
CT = "{%s}" % NS["ct"]
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

for prefix, uri in NS.items():
    if prefix in {"ct", "pr"}:
        continue
    ET.register_namespace(prefix, uri)


def para_text(p: ET.Element) -> str:
    return "".join((t.text or "") for t in p.findall(".//w:t", NS)).strip()


def para_style(p: ET.Element) -> str:
    ppr = p.find("w:pPr", NS)
    if ppr is None:
        return ""
    ps = ppr.find("w:pStyle", NS)
    if ps is None:
        return ""
    return ps.get(W + "val", "")


def set_para_text(p: ET.Element, text: str, run_template: ET.Element | None = None) -> None:
    ppr = p.find("w:pPr", NS)
    rpr = None
    src_r = run_template if run_template is not None else p.find("w:r", NS)
    if src_r is not None:
        src_rpr = src_r.find("w:rPr", NS)
        if src_rpr is not None:
            rpr = copy.deepcopy(src_rpr)
    for child in list(p):
        if child is not ppr:
            p.remove(child)
    r = ET.Element(W + "r")
    if rpr is not None:
        r.append(rpr)
    t = ET.SubElement(r, W + "t")
    t.set(XML_SPACE, "preserve")
    t.text = text
    p.append(r)


def clone_text_para(template: ET.Element, text: str) -> ET.Element:
    p = copy.deepcopy(template)
    set_para_text(p, text)
    return p


def find_first(body: ET.Element, *, style: str | None = None, text: str | None = None, drawing: bool | None = None) -> ET.Element:
    for p in body.findall("w:p", NS):
        if style is not None and para_style(p) != style:
            continue
        if text is not None and para_text(p) != text:
            continue
        if drawing is not None and (p.find(".//w:drawing", NS) is not None) != drawing:
            continue
        return p
    raise RuntimeError("Template paragraph not found")


def next_rel_id(rels_root: ET.Element) -> str:
    nums = []
    for rel in rels_root.findall("pr:Relationship", NS):
        rid = rel.get("Id", "")
        m = re.fullmatch(r"rId(\d+)", rid)
        if m:
            nums.append(int(m.group(1)))
    return f"rId{max(nums) + 1}"


def ensure_png_content_type(content_types_root: ET.Element) -> None:
    for child in content_types_root.findall("ct:Default", NS):
        if child.get("Extension") == "png":
            return
    ET.SubElement(
        content_types_root,
        CT + "Default",
        {"Extension": "png", "ContentType": "image/png"},
    )


def next_docpr_id(doc_root: ET.Element) -> int:
    ids = [int(node.get("id")) for node in doc_root.findall(".//wp:docPr", NS)]
    return max(ids) + 1


def make_image_para(
    template: ET.Element,
    rels_root: ET.Element,
    files: dict[str, bytes],
    content_types_root: ET.Element,
    doc_root: ET.Element,
    img_path: Path,
    media_name: str,
    descr: str,
    width_emu: int = 5_400_000,
) -> ET.Element:
    ensure_png_content_type(content_types_root)

    rel_id = next_rel_id(rels_root)
    media_target = f"media/{media_name}"
    ET.SubElement(
        rels_root,
        "{%s}Relationship" % NS["pr"],
        {
            "Id": rel_id,
            "Type": "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
            "Target": media_target,
        },
    )
    files[f"word/{media_target}"] = img_path.read_bytes()

    with Image.open(img_path) as img:
        px_w, px_h = img.size
    height_emu = int(px_h * width_emu / px_w)

    p = copy.deepcopy(template)
    blip = p.find(".//a:blip", NS)
    if blip is None:
        raise RuntimeError("Image template missing blip")
    blip.set(R + "embed", rel_id)
    ext_lst = blip.find("a:extLst", NS)
    if ext_lst is not None:
        blip.remove(ext_lst)

    extent = p.find(".//wp:extent", NS)
    xfrm_ext = p.find(".//a:xfrm/a:ext", NS)
    if extent is None or xfrm_ext is None:
        raise RuntimeError("Image template missing extent")
    extent.set("cx", str(width_emu))
    extent.set("cy", str(height_emu))
    xfrm_ext.set("cx", str(width_emu))
    xfrm_ext.set("cy", str(height_emu))

    docpr_id = next_docpr_id(doc_root)
    docpr = p.find(".//wp:docPr", NS)
    cnvpr = p.find(".//pic:cNvPr", NS)
    if docpr is not None:
        docpr.set("id", str(docpr_id))
        docpr.set("name", media_name)
        docpr.set("descr", descr)
    if cnvpr is not None:
        cnvpr.set("id", str(docpr_id))
        cnvpr.set("name", media_name)
        cnvpr.set("descr", descr)
    return p


def build_chapter_elements(
    h2_template: ET.Element,
    h3_template: ET.Element,
    body_template: ET.Element,
    caption_template: ET.Element,
    image_template: ET.Element,
    rels_root: ET.Element,
    files: dict[str, bytes],
    content_types_root: ET.Element,
    doc_root: ET.Element,
) -> list[ET.Element]:
    elements: list[ET.Element] = []

    def h2(text: str) -> None:
        elements.append(clone_text_para(h2_template, text))

    def h3(text: str) -> None:
        elements.append(clone_text_para(h3_template, text))

    def body(*paragraphs: str) -> None:
        for paragraph in paragraphs:
            elements.append(clone_text_para(body_template, paragraph))

    def figure(png_name: str, caption: str, descr: str) -> None:
        img_path = IMG_DIR / png_name
        elements.append(
            make_image_para(
                image_template,
                rels_root,
                files,
                content_types_root,
                doc_root,
                img_path,
                png_name,
                descr,
            )
        )
        elements.append(clone_text_para(caption_template, caption))

    body(
        "本章围绕前一章完成的 RTL 集成结果，对 phoeniX 平台上的三种计算形态开展系统实验：精确模式、单路 SETA 近似模式以及 ATMR 模式。实验目标不是单纯给出某一项误差或某一条程序的运行结果，而是从功能正确性、近似误差特征、容错投票能力和程序级可运行性四个维度，判断当前设计是否已经形成可用的处理器级实现闭环。",
        "结合项目中的实验日志、可视化图和专题文档，本章按照“实验环境与设置—功能验证—SETA 参数实验—单路近似结果分析—ATMR 与投票器分析—故障注入与可靠性分析—综合讨论”的顺序组织内容。需要说明的是，当前阶段尚未完成 Phoenix 上的后端综合功耗测量，因此与论文原始 SETA 器件级结果相关的功耗或 PNP 结论，本文主要用来解释参数选择依据，而不把它们直接当作本平台已完成的后端测量结果。"
    )

    h2("5.1 实验环境与实验设置")
    body(
        "本章实验以 phoeniX 开源 RTL 为基础平台，验证对象集中在 ALU 加法路径。硬件描述语言采用 Verilog-2001，功能与整机回归主要通过 Icarus Verilog 仿真环境完成；主机侧应用误差评估和可视化则使用仓库内保留的 Python 脚本执行。实验数据均来自项目现有日志和自动生成图形，其中整机回归日志位于 test_logs 目录，图像 workload 和 SETA 参数扫描结果分别保存在 visualizations 与 visualizations_seta 相关文档中。",
        "为了覆盖不同控制模式，本章统一采用四组代表性 CSR 配置：alucsr=0 对应精确模式，alucsr=0x3 对应单路 SETA 模式，alucsr=0xFF080725 对应保守 ATMR 模式，alucsr=0x00080725 作为更激进的 ATMR 对照配置。其中保守 ATMR 配置采用“1 路精确 + 1 路保守 CSA + 1 路 SETA + 阈值投票”的组合；激进配置则保留相同的三 lane 框架，但使用更强的近似误差控制，用于观察稳定性边界。",
        "实验评价指标分为三类。第一类是功能指标，主要包括 sample 与 user 程序的通过数、失败数、跳过数以及代表性程序 bubble_sort 的完成周期；第二类是精度指标，针对 16×16 灰度图像 3×3 blur workload 统计 MAE、NMAE、最大绝对误差和像素变化比例，并针对 SETA 进行 8-bit 穷举加法的 MAE、NMED、ER 和 mean bias 计算；第三类是可靠性指标，重点观察误差容忍投票器在单 lane 故障注入、双 lane 负对照和不同 lane 混合结构下的屏蔽能力。"
    )

    h2("5.2 功能正确性验证")
    body(
        "功能正确性验证的核心问题是：不同 CSR 配置是否真的切换到目标硬件路径、SETA 与 ATMR 的新增逻辑是否在单元级按预期工作、以及这些路径接入整机后是否会破坏原有程序执行语义。为此，本节将验证过程拆分为四个层次，分别对应模式切换、SETA 单元、ATMR 单元和整机程序级回归。"
    )

    h3("5.2.1 CSR模式切换验证")
    body(
        "CSR 模式切换验证主要针对 alucsr 的运行时控制语义展开。由于 phoeniX 沿用标准 RISC-V SYSTEM 指令与 CSR 读改写机制，软件层不需要改写 ADD、ADDI 和 SUB 等整数指令的编码，只需改变 alucsr 位域，即可在精确、单路 SETA 与 ATMR 模式之间切换。换言之，实验首先需要确认不同 CSR 值对应的并不是“同一路硬件上的标签变化”，而是 ALU 内部执行通路和投票行为的真实切换。",
        "从整机回归结果看，精确模式、单路 SETA 模式和保守 ATMR 模式均保持 7 项通过、0 项失败、2 项跳过，说明模式切换机制已经稳定融入现有 sample 与 user 程序回归流程。其中 bubble_sort 在精确模式和 SETA 模式下都在 37818 cycles 完成，而 ATMR 保守配置在 37820 cycles 完成，仅引入 2 cycles 的运行时扰动。相比之下，更激进的 ATMR 配置 alucsr=0x00080725 在当前超时阈值内无法完成 bubble_sort，说明 CSR 接口虽然统一，但不同 lane 组合和近似强度会直接影响整机稳定性。"
    )
    figure(
        "ch5_mode_switch_summary.png",
        "图5-1  代表性 CSR 模式切换与程序级运行结果汇总",
        "chapter5_mode_switch_summary",
    )
    body(
        "如图5-1所示，当前实验至少给出了三项可以直接支撑论文论断的证据：第一，alucsr=0 时系统保持精确基线；第二，alucsr=0x3 能在真正开启 ALU 近似的情况下仍维持当前保留程序集稳定运行；第三，ATMR 并不是只要打开就一定稳定，它还受到近似 lane 强度和投票参数的共同约束。这些结果说明控制模式与 CSR 寄存器设计不仅在 RTL 语义上成立，而且已经在程序层真正生效。"
    )

    h3("5.2.2 SETA单元级验证")
    body(
        "SETA 单元级验证通过 Arithmetic_Logic_Unit_SETA_Testbench.v 完成，重点覆盖三类场景：alucsr=0 时应选择精确加法器，alucsr[2:1]=00 时应选择原有 CSA 路径，alucsr[2:1]=01 时应选择新增 SETA 路径。测试向量首先使用 a=0x0000FFFF、b=0x00000001 这组能够同时触发精确进位和近似误差的输入，检查结果选择逻辑是否正确；随后针对论文最终固定参数 i=7，又额外构造 a=0x00000080、b=0x00000080 的触发向量，用于观察 trigger_pair_detect、lower_fill_mask 和 SETA 输出之间的对应关系。",
        "其中，第二组触发向量的意义尤其重要。它直接命中近似区第 7 位的 pair_detect 信号，从而验证当前 RTL 中采用的单触发位 lower-fill 逻辑确实已经按论文式结构实现：当触发位为 1 时，更低位被统一填充为 1，高位精确区则使用该触发信号作为边界进位估计。这说明本文后续关于 i=7 的参数分析，建立在已经被 testbench 实际触发和观测过的 RTL 行为之上，而不是停留在静态代码假设上。"
    )
    figure(
        "ch5_seta_unit_validation.png",
        "图5-2  SETA 单元级验证覆盖场景与关键观测结果",
        "chapter5_seta_unit_validation",
    )
    body(
        "如图5-2所示，SETA 单元级验证同时证明了两件事：一是 CSR 选择逻辑能够在精确、CSA 和 SETA 三条单路加法路径之间正确切换；二是最终固定的 i=7 触发位已经在独立 testbench 中得到了功能性验证。结合前文的 RTL 集成方式，这意味着本文并未为 SETA 引入新的流水线接口或控制信号，而是在不修改原始 pipeline 框架的前提下实现了近似路径扩展。"
    )

    h3("5.2.3 ATMR单元级验证")
    body(
        "ATMR 单元级验证通过 Arithmetic_Logic_Unit_ATMR_Testbench.v 完成，目标是验证误差容忍投票器在不同冗余组合下是否能够走到预期决策路径。实验覆盖四类关键场景：2 路精确 + 1 路 SETA 形成精确多数；1 路精确 + 1 路 CSA + 1 路 SETA 在无精确多数时触发 reference lane + threshold 的阈值投票；strict 模式下直接回退参考精确 lane；以及 F-ATMR 场景下的近似多数或中位值回退路径。",
        "这一组单元级结果的意义在于，它们把 ATMR 表决器从“结构存在”推进到了“决策逻辑被逐项触发并验证”。对于近似冗余系统而言，这一点比单纯观察某一次程序运行是否通过更重要，因为它直接说明 exact majority、threshold-aware voting、strict fallback 和 F-ATMR path 都已在当前 RTL 中具备可观测、可复验的功能行为。"
    )
    figure(
        "ch5_atmr_unit_validation.png",
        "图5-3  ATMR 单元级验证场景与投票器行为覆盖",
        "chapter5_atmr_unit_validation",
    )
    body(
        "如图5-3所示，当前单元级验证已经覆盖了 ATMR 表决器最关键的四条决策路径。尤其是在混合 ATMR 场景下，reference lane、strict 模式和 threshold 字段不再只是控制位定义，而是已经通过 testbench 驱动真正影响了表决器输出。因此，第 4 章中关于误差容忍投票器分层决策逻辑的描述，在这里获得了直接的实验支撑。"
    )

    h3("5.2.4 整机程序级回归验证")
    body(
        "整机程序级回归验证用于回答一个更工程化的问题：新增的 SETA 与 ATMR 电路，是否已经从独立 testbench 接入到了 phoeniX 顶层，并且能够在真实程序流中保持可运行性。当前保留回归包含 sample/bubble_sort、sample/factorial、sample/factorial_abi、sample/fibonacci、sample/find_max_array、sample/sum1ton 和 user/TellMeWhy 共 7 个可运行程序，另有 2 个 user 测例因缺少标准入口文件被跳过。",
        "结果表明，alucsr=0x3 的 SETA 模式和 alucsr=0xFF080725 的保守 ATMR 模式都可以在整机层维持 7 PASS / 0 FAIL / 2 SKIP。bubble_sort 的细粒度对照更能说明问题：精确模式和 SETA 模式均在 37818 cycles 完成，ATMR 保守配置在 37820 cycles 完成，而激进配置则超时。这说明当前阶段的系统级收益并不体现为程序加速，而首先体现为“近似路径和容错路径已经真正进入程序执行流程，且保守工作点可运行”。"
    )
    figure(
        "seta_bubble_sort_focus.png",
        "图5-4  bubble_sort 在精确、SETA 与对照近似配置下的程序级表现",
        "chapter5_bubble_sort_focus",
    )
    body(
        "如图5-4所示，SETA 与精确模式在代表性整数程序上的完成周期保持一致，而旧的激进近似配置则无法在当前超时阈值内完成任务。将这一结果与图5-1中的模式切换汇总结合起来，可以得到一个更完整的结论：phoeniX 当前已经形成“精确—单路近似—ATMR”三种模式共存的整机级运行框架，其中保守 SETA 与保守 ATMR 均具备程序级可运行性。"
    )

    h2("5.3 SETA误差与参数实验")
    body(
        "为了给 SETA 最终参数选择提供依据，本文对触发位 i=3~7 进行了系统扫描。实验保持 WIDTH=32 和 APPROX_WIDTH=8 不变，只改变 TRIGGER_BIT 的取值，并从三个层面采样其影响：一是主机侧 16×16 灰度图像 3×3 blur workload 的 MAE 和 NMAE；二是对全部 8-bit 输入对进行穷举加法，统计 MAE、NMED、ER 和 mean bias；三是用 lower-fill fanout targets 和 mean lower-fill ones 作为结构复杂度代理指标，辅助解释不同 i 值的实现代价。",
        "本次已经完成的结果显示，i 的最优点具有明显 workload 相关性：在当前 blur workload 上，i=4 获得最低 MAE=37.831；而在 8-bit 穷举加法上，i=7 获得最低 NMED=0.109222。与此同时，i 越小，lower-fill 的 fanout 目标位越少，结构更简单，但误差不会随之单调改善。因此，若只依据单一图像 workload 来选参数，容易把结构复杂度和通用加法精度之间的折中关系掩盖掉。"
    )
    figure(
        "seta_trigger_sweep_tradeoff.png",
        "图5-5  SETA 触发位 i=3~7 的误差与结构复杂度折中结果",
        "chapter5_seta_trigger_sweep",
    )
    body(
        "如图5-5所示，i=4 对当前 blur workload 最友好，但 i=7 在穷举加法上的整体误差表现更稳，并且与论文中通过 PNP 指标得到的最终参数选择保持一致。综合通用算术误差、程序级稳定性以及与原论文口径的一致性，本文最终将 i=7 固定为 SETA 的实现参数，并在单路 SETA 与 ATMR 中的 SETA lane 上统一采用该配置。"
    )

    h2("5.4 单路近似模式实验结果分析")
    body(
        "单路近似模式实验的关键目的，是比较当前 phoeniX 平台上几种 ALU 近似路径在“应用输出质量”和“程序级可运行性”这两个维度上的差异。与只看电路级误差不同，处理器级近似必须同时回答两个问题：一是近似结果偏差是否可接受，二是程序是否仍能正常结束。为此，本文把原有激进 CSA、中等 CSA、保守 CSA 与新增 SETA 放在同一 blur workload 上对比，并结合 bubble_sort 运行结果进行综合分析。",
        "从数值指标看，SETA(i=7) 在当前 blur workload 上的 MAE 为 42.168，NMAE 为 16.53%，明显高于保守 CSA，也没有优于激进和中等强度的 CSA 配置；其中激进 CSA 的 MAE 为 25.831，中等 CSA 的 MAE 为 20.974，而保守 CSA 在该 workload 上与精确输出一致。也就是说，如果只根据这一组图像任务的误差大小做判断，SETA 不是最优的单路近似路径。"
    )
    figure(
        "seta_image_tradeoff.png",
        "图5-6  单路近似模式下 SETA 与不同 CSA 配置的误差指标对比",
        "chapter5_single_path_tradeoff",
    )
    body(
        "然而，若把程序级稳定性纳入分析，结论就会发生变化。SETA 虽然在图像质量上不占优，但它能够在 alucsr=0x3 的真实 ALU 近似模式下保持当前保留程序集稳定通过，而旧的激进 CSA 配置会导致 bubble_sort 超时。这说明单路近似路径不能只用单一应用误差指标评价，更合理的口径是：SETA 当前的主要价值在于提供了一条“真正开启 ALU 近似后仍可运行”的近似执行路径。"
    )
    figure(
        "seta_image_output_compare.png",
        "图5-7  单路近似模式下的输出图像与误差热图对比",
        "chapter5_single_path_outputs",
    )
    body(
        "图5-7进一步把图5-6中的数字结果转化为可视化现象：SETA 模式在当前 blur workload 上存在明显的输出偏差，而保守 CSA 与精确结果几乎重合。因此，本文对单路近似模式的结论并不是“SETA 已经全面优于原有近似路径”，而是“SETA 在程序级可运行性与误差容忍之间形成了另一种折中点”，这也正是后续将其引入 ATMR 近似 lane 的动机所在。"
    )

    h2("5.5 ATMR功能与投票器实验结果分析")
    body(
        "ATMR 功能与投票器实验的重点，在于观察三 lane 结构和误差容忍表决器是否能够在真实程序与 testbench 两个层面共同工作。与传统 TMR 只关心“任意两路是否完全相等”不同，本文的 ATMR 还需要处理近似 lane 之间的轻微数值偏差，因此 reference lane、threshold 和 strict 模式的组合成为影响结果的关键因素。",
        "从已验证配置看，0x00040605 主要用于构造“2 路精确 + 1 路 SETA”的精确多数场景，此时投票器直接输出精确多数值；0xFF080725 则用于构造“1 路精确 + 1 路保守 CSA + 1 路 SETA”的混合 ATMR 场景，此时在无精确多数时，表决器可以利用 reference lane 与 threshold 字段完成阈值感知投票；若 strict 位置 1，则在同样的混合场景下，表决器会禁止阈值内软一致，直接回退到参考精确 lane。F-ATMR 场景则进一步验证了在不存在精确 lane 的情况下，中位值与近似多数路径仍可工作。",
        "这些结果说明，ATMR 的有效性并不只取决于“三路冗余是否存在”，而是取决于冗余结构和投票策略是否共同形成一个稳定工作点。保守配置 0xFF080725 之所以能够在整机程序中维持稳定，根本原因并不只是它保留了一条精确 lane，还因为保守 CSA 强度、SETA 的误差分布以及投票阈值共同构成了一个可用的误差容忍窗口。相反，0x00080725 虽然仍然属于三 lane ATMR，但由于近似 lane 偏差过大，系统已经超出当前表决器能够稳定接纳的范围。"
    )

    h2("5.6 故障注入实验与可靠性分析")
    body(
        "故障注入实验通过 Arithmetic_Logic_Unit_ATMR_Fault_Injection_Testbench.v 进行，采用的故障模型是在投票器输入前的 lane 输出线上使用 force/release 注入单次瞬态位翻转。该方法的优点是可以直接考察表决器对单 lane 异常输出的屏蔽能力，而不会把故障定位问题与流水线状态传播问题混在一起。实验分别覆盖三路精确 TMR、混合 ATMR（1 精确 + CSA + SETA）以及 F-ATMR 三种结构。",
        "实验日志表明，在三类结构中，只要健康输出能够形成精确多数或阈值内共识，任意单 lane 的瞬态位翻转都不会改变最终投票结果。例如，在混合 ATMR 和 F-ATMR 场景下，自动搜索得到的安全共识向量均为 a=1、b=2、sum=3，随后对任意单条 lane 注入故障后，最终 voted_out 仍保持为 3。该结果说明当前误差容忍投票器不仅能处理近似偏差，还具备对单个模块瞬态输出错误的屏蔽能力。"
    )
    figure(
        "ch5_fault_injection_summary.png",
        "图5-8  ATMR 故障注入实验结果与可靠性边界汇总",
        "chapter5_fault_injection_summary",
    )
    body(
        "图5-8中的负对照实验进一步明确了当前设计的可靠性边界：当两条 lane 同时被强制为相同错误值时，投票器会被错误多数拉向错误输出。因此，本文更准确的表述应是“当前设计已经验证了单故障屏蔽能力”，而不是“已经具备任意多故障容错能力”。此外，本实验仍局限于投票器输入前的组合输出级瞬态错误，尚未覆盖触发器、存储单元或跨周期状态传播故障，这也是后续可靠性实验需要继续扩展的方向。"
    )

    h2("5.7 实验结果综合讨论")
    body(
        "综合本章实验，可以把当前 phoeniX 上的三模式 ALU/ATMR 实现概括为“功能可运行、误差有取舍、容错有边界”。首先，从功能角度看，精确模式、SETA 模式和保守 ATMR 模式已经全部打通从 CSR 控制、ALU 路径选择到整机程序执行的闭环；其次，从误差角度看，SETA 的最优参数并不由单一 workload 决定，i=4 在 blur workload 上更优，但 i=7 在穷举加法和原论文 PNP 口径上更稳，因此本文选择 i=7 作为平台级固定设计点；最后，从可靠性角度看，ATMR 在保守工作点下已经能以极小的程序级周期扰动换取单 lane 故障屏蔽能力，但其稳定性依然受到近似强度与投票参数的共同制约。",
        "这些结果也说明，处理器级近似与容错实验不能照搬器件级或单工作负载的评价思路。对于单路近似路径，若只看 blur 误差，SETA 并不占优；若只看程序级稳定性，SETA 又比激进 CSA 更适合作为实际可开启的 ALU 近似方案。对于 ATMR，三 lane 架构本身并不能自动带来稳定性提升，reference lane、strict 模式、threshold 以及近似 lane 的误差分布必须共同匹配，才能形成可用的系统级配置。"
    )
    figure(
        "seta_phoenix_progress_gap.png",
        "图5-9  当前 Phoenix 集成结果中的已实现进展与剩余差距",
        "chapter5_progress_gap",
    )
    body(
        "如图5-9所示，当前已经实测到的进展主要包括：ALU 近似真正开启后程序仍可运行，ATMR 保守配置已接入整机，SETA 的 RTL 结构已统一到 i=7 的单触发位实现，以及单 lane 故障屏蔽能力已通过故障注入验证。剩余差距则主要体现在三个方面：一是缺少 Phoenix 后端综合后的真实功耗和 PNP 数据；二是当前 blur workload 不能代表所有应用场景；三是可靠性实验尚未覆盖时序单元、跨周期状态传播和多故障情形。因此，本文的实验结论更适合被概括为“处理器级实现闭环已经建立，系统级优化仍有继续深入空间”。"
    )

    h2("5.8 本章小结")
    body(
        "本章基于项目中的文档、日志和可视化结果，系统完成了第 5 章实验设计与结果分析。实验表明：基于 CSR 的模式切换机制已经能够稳定驱动精确、单路 SETA 和保守 ATMR 三种工作模式；SETA 单元与 ATMR 单元都通过了独立 testbench 验证，并在整机程序级回归中证明可接入真实执行路径；SETA 触发位参数选择具有 workload 相关性，但综合通用加法误差、程序稳定性和原论文 PNP 结论后，i=7 仍是更稳妥的最终设计参数；ATMR 在保守工作点下能够通过误差容忍投票器屏蔽单 lane 故障，并以很小的程序级周期代价维持整机运行稳定。",
        "总体而言，phoeniX 当前已经完成从 RTL 集成、模式控制、功能验证到误差与可靠性分析的实验闭环，为后续开展更大规模应用 workload、后端综合功耗测量以及更复杂故障模型下的评估提供了坚实基础。"
    )

    return elements


def main() -> None:
    if not BACKUP_PATH.exists():
        BACKUP_PATH.write_bytes(DOCX_PATH.read_bytes())

    with ZipFile(DOCX_PATH, "r") as zin:
        files = {name: zin.read(name) for name in zin.namelist()}

    doc_root = ET.fromstring(files["word/document.xml"])
    body = doc_root.find("w:body", NS)
    if body is None:
        raise RuntimeError("Document body not found")
    rels_root = ET.fromstring(files["word/_rels/document.xml.rels"])
    content_types_root = ET.fromstring(files["[Content_Types].xml"])

    h2_template = find_first(body, style="3")
    h3_template = find_first(body, style="4")
    body_template = find_first(body, style="49")
    caption_template = find_first(body, style="43")
    image_template = find_first(body, drawing=True)

    chapter5_heading = find_first(body, text="实验设计与结果分析")
    chapter6_heading = find_first(body, text="总结与展望")

    children = list(body)
    start_idx = children.index(chapter5_heading) + 1
    end_idx = children.index(chapter6_heading)
    for idx in range(end_idx - 1, start_idx - 1, -1):
        body.remove(children[idx])

    new_elements = build_chapter_elements(
        h2_template,
        h3_template,
        body_template,
        caption_template,
        image_template,
        rels_root,
        files,
        content_types_root,
        doc_root,
    )

    insert_pos = start_idx
    for elem in new_elements:
        body.insert(insert_pos, elem)
        insert_pos += 1

    files["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    files["word/_rels/document.xml.rels"] = ET.tostring(rels_root, encoding="utf-8", xml_declaration=True)
    files["[Content_Types].xml"] = ET.tostring(content_types_root, encoding="utf-8", xml_declaration=True)

    with ZipFile(DOCX_PATH, "w", ZIP_DEFLATED) as zout:
        for name, data in files.items():
            zout.writestr(name, data)

    print(f"Updated chapter 5 in {DOCX_PATH}")


if __name__ == "__main__":
    main()
