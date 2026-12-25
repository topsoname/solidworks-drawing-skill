"""Plan from an operation model, two aligned projections and explicit datum ends."""
from process_blank_check import compare_outline
from process_chain import fields, require
from process_open_slots import openings
from process_slot_layout import arrange
from process_slot_scheme import dimension_scheme
from process_slot_targets import plates


def prepare(job):
    fields(job, ('drawing','layout','stock','source','registration','datums','paper'))
    drawing = job['drawing']
    require(drawing['stage']=='plate_blanking' and drawing['units']=='mm',
            '仅适用于毫米制板件下料工序')
    proof = drawing['proof']
    part = job['stock']
    require(part['model_digest']==proof['model']['sha256'], '工序模型与图纸不一致')
    main,side,normal = plates(proof,job['layout'],part['config'])
    stock,verified = compare_outline(part,job['source'],job['registration'],normal)
    shape = openings(stock)
    scheme = dimension_scheme(stock,shape,job['datums'])
    result = arrange(stock,shape,main,side,scheme,job['paper'])
    require(len(scheme['controls'])==len(result['dimensions']), '排版遗漏控制尺寸')
    return dict(status='review_only',complete=True,approved=False,released=False,
                model_digest=part['model_digest'],config=part['config'],stock=verified,
                scheme=scheme,plan=result,checkpoints=[]), (stock,shape,main,side)


def slot_plan(job):
    """Read only. Run the separate native readback after actual placement."""
    try:
        out,_ = prepare(job)
        return out
    except ValueError as exc:
        return dict(status='hold',complete=False,approved=False,released=False,
                    checkpoints=[dict(kind='slot_plan',detail=str(exc))])
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError('缺少实物、视图、基准或图幅资料') from exc
