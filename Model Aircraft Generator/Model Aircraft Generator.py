"""Fusion native two-column parameter editor. All lengths are in mm."""
import copy
import traceback
from pathlib import Path
import adsk.core as ac
import adsk.fusion as af
from .airfoils import FOILS, parse_dat
from .layout import DEFAULT, COEF, OPTIONAL, BAY, MOUNTS, layout
from .geometry import previous, regenerate

CMD_ID = 'ModelAircraftGenerator_Generate'
TITLE = 'Model Aircraft Generator'
CREDIT = 'Eric/王工下班啦'
MAIN_ACTIONS = ('编辑经验公式 · Coefficients','导入翼型 · Import DAT','预览外形 · Preview')
COEF_ACTIONS = ('应用并返回 · Apply','重置 · Reset','放弃更改 · Discard')
_handlers = []
_active = []
_session = None


def panel(ui):
    return ui.workspaces.itemById('FusionSolidEnvironment').toolbarPanels.itemById('SolidCreatePanel')


def bind(event,handler,refs):
    if not event.add(handler):
        raise RuntimeError('无法连接 Fusion 命令事件。 Could not register the Fusion event.')
    refs.append(handler)


def run(context):
    ui = ac.Application.get().userInterface
    try:
        if _handlers:
            return
        icons = str(Path(__file__).with_name('resources'))
        definition = ui.commandDefinitions.itemById(CMD_ID) or ui.commandDefinitions.addButtonDefinition(
            CMD_ID,TITLE,'生成或更新固定翼航模，含独立舱盖和舵面。\nCreate or update a fixed-wing model with a separate hatch and control surfaces.',icons)
        bind(definition.commandCreated,Created(),_handlers)
        if not panel(ui).controls.itemById(CMD_ID):
            panel(ui).controls.addCommand(definition)
    except Exception:
        ac.Application.get().log(traceback.format_exc())
        ui.messageBox('插件启动失败，请查看日志。 Add-in startup failed. Check the Fusion log.',TITLE)


def stop(context):
    global _session
    ui = ac.Application.get().userInterface
    control = panel(ui).controls.itemById(CMD_ID)
    if control:
        control.deleteMe()
    definition = ui.commandDefinitions.itemById(CMD_ID)
    if definition:
        definition.deleteMe()
    _active.clear()
    _handlers.clear()
    _session = None


def menu(inputs,ident,label,choices,selected):
    control = inputs.addDropDownCommandInput(ident,label,ac.DropDownStyles.TextListDropDownStyle)
    for i,name in enumerate(choices):
        control.listItems.add(name,i == selected,'')
    return control


class Editor:
    def __init__(self,command,params):
        self.command = command
        self.inputs = command.commandInputs
        self.custom = params.get('custom')
        self.coefficients = dict(params.get('coef',{}))
        self.suspend = False
        self.foils = list(FOILS)
        self.preview_requested = False
        command.isExecutedWhenPreEmpted = False
        command.okButtonText = '生成 / 更新 · Build / Update'
        command.cancelButtonText = '取消 · Cancel'
        # Do not reposition or resize on reactivation after pan/orbit.
        command.setDialogInitialSize(890,520)
        command.setDialogMinimumSize(890,380)
        actions = self.inputs.addTableCommandInput('actions','操作 · Actions',3,'1:1:1')
        actions.hasGrid = False
        actions.minimumVisibleRows = 1
        actions.maximumVisibleRows = 1
        self.actions = actions
        for col,(key,label) in enumerate(zip(('formula','upload','previewModel'),MAIN_ACTIONS)):
            actions.addCommandInput(self.inputs.addBoolValueInput(key,label,False,'',False),0,col)
        self.editing = False
        self.main = self.table('main','航模尺寸 · Dimensions',13)
        self.place(self.main,menu(self.inputs,'foil','主翼翼型 · Airfoil *',list(FOILS.values())+[self.custom['name'] if self.custom else '自定义 · Custom DAT'],
                   self.foils.index(params['foil']) if params['foil'] in FOILS else len(self.foils)),0,0)
        self.place(self.main,menu(self.inputs,'mount','主翼位置 · Wing position *',MOUNTS,params['mount']),1,0)
        rows = [('span','全翼展 · Wingspan (mm) *'),('root','翼根弦长 · Root chord (mm) *'),
                ('dihedral','单侧上反角 · Dihedral (°) *'),('sweep','前缘后掠角 · LE sweep (°) *'),('taper','主翼梢弦/根弦 · Wing tip/root *')]
        for row,(key,label) in enumerate(rows,2):
            self.place(self.main,self.inputs.addStringValueInput(key,label,f'{params[key]:.12g}'),row,0)
        def dimension(key,row,col):
            label = BAY[key] if key in BAY else OPTIONAL[key][0]
            label += '' if key in ('th','tv') else ' (mm)'
            if key in BAY:
                label += ' *'
            value = params.get('opt',{}).get(key)
            field = self.inputs.addStringValueInput('o_'+key,label,'' if value is None else f'{value:.12g}')
            self.place(self.main,field,row,col)
        for row,key in enumerate(('bh','ch','th','bv','cv','tv'),7):
            dimension(key,row,0)
        for row,key in enumerate(('nose','dx','height','width','peak','wall','hatchLength',
                                  'ailL','ailW','eleL','eleW','rudL','rudW'),0):
            dimension(key,row,2)
        self.formula = self.table('formulaTable','经验公式 · Coefficients',15)
        self.formula.isVisible = False
        self.footer = self.inputs.addTableCommandInput('footer','摘要 · Summary',2,'87:13')
        self.footer.hasGrid = False
        self.footer.minimumVisibleRows = self.footer.maximumVisibleRows = 1
        self.footer.rowSpacing = 0
        self.info = self.inputs.addTextBoxCommandInput('info','', '',1,True)
        self.footer.addCommandInput(self.info,0,0)
        self.signature(self.footer,'credit',0,1)
        self.info.tooltip = ('翼面积、平均气动弦长、展弦比、机身长度、整机焦点距主翼根部前缘的纵向距离，向后为正。\n'
                             'Wing area, mean aerodynamic chord (MAC), aspect ratio (AR), fuselage length and '
                             'neutral point (NP) measured aft of the wing root leading edge (LE).')
        self.info_hint = self.info.tooltip
        self.update()

    def signature(self,table,ident,row,column):
        signature = self.inputs.addTextBoxCommandInput(ident,'','<b>'+CREDIT+'</b>',1,True)
        table.addCommandInput(signature,row,column)

    def table(self,ident,label,visible):
        table = self.inputs.addTableCommandInput(ident,label,4,'29:15:32:13')
        table.hasGrid = False
        table.minimumVisibleRows = 3
        table.maximumVisibleRows = visible
        table.rowSpacing = 0
        table.columnSpacing = 6
        return table

    def place(self,table,control,row,col):
        label = self.inputs.addStringValueInput('label_'+control.id,'',control.name)
        label.isReadOnly = True
        label.tooltip = control.name
        table.addCommandInput(label,row,col)
        table.addCommandInput(control,row,col+1)

    def value(self,key,unit='',optional=False):
        raw = self.inputs.itemById(key).value.strip()
        if not raw:
            if optional:
                return None
            raise ValueError(self.inputs.itemById(key).name+' 必须填写。 A value is required.')
        units = ac.Application.get().activeProduct.unitsManager
        if not units.isValidExpression(raw,unit):
            raise ValueError(self.inputs.itemById(key).name+' 数值或单位无效。 Invalid value or unit.')
        value = units.evaluateExpression(raw,unit)
        if unit == 'mm':
            value *= 10
        elif unit == 'deg':
            import math
            value = math.degrees(value)
        return value

    def params(self):
        get = self.inputs.itemById
        p = dict(foil=(self.foils+['dat'])[get('foil').selectedItem.index],
                 mount=get('mount').selectedItem.index,coef=dict(self.coefficients),opt={})
        for key in ('span','root','dihedral','sweep','taper'):
            p[key] = self.value(key,'mm' if key in ('span','root') else 'deg' if key in ('dihedral','sweep') else '')
        for key in (*BAY,*OPTIONAL):
            val = self.value('o_'+key,'' if key in ('th','tv') else 'mm',True)
            if val is not None:
                p['opt'][key] = val
        if p['foil'] == 'dat':
            p['custom'] = self.custom
        return p

    def report(self,message):
        if self.editing:
            ac.Application.get().userInterface.messageBox(str(message),TITLE)
            return
        self.info.text = str(message)
        self.info.tooltip = str(message)

    def update(self):
        try:
            s = layout(**self.params())
            dims = s['dims']
            for key in (*BAY,*OPTIONAL):
                field = self.inputs.itemById('o_'+key)
                unit = '' if key in ('th','tv') else ' mm'
                field.tooltip = f'采用值 / Current {dims[key]:.3f}{unit}。留空自动计算。 Leave blank for automatic sizing.'
            self.info.tooltip = self.info_hint
            self.info.text = (
                f'翼面积 Area {s["area"]/10000:.2f} dm² 平均气动弦 MAC {s["mac"]:.1f} mm '
                f'展弦比 AR {s["ar"]:.2f} 机身长 Length {s["length"]:.1f} mm '
                f'焦点距前缘 NP–LE {s["focus"]:+.1f} mm')
            return True
        except Exception as exc:
            self.report(exc)
            return False

    def populate_formula(self):
        # Fusion can lay out buttons from an initially hidden table next to
        # the summary. Create its controls only when the table is first shown.
        for i,(key,(label,default,lo,hi)) in enumerate(COEF.items()):
            control = self.inputs.addStringValueInput('c_'+key,label,f'{self.coefficients.get(key,default):.12g}')
            control.tooltip = f'默认 / Default {default:g}　范围 / Range {lo:g} – {hi:g}。手填尺寸优先。 Entered dimensions take priority.'
            self.place(self.formula,control,i//2,(i%2)*2)
        row = (len(COEF)+1)//2
        for col,(key,label) in enumerate(zip(('applyCoef','resetCoef','cancelCoef'),COEF_ACTIONS)):
            self.formula.addCommandInput(self.inputs.addBoolValueInput(key,label,False,'',False),row,col)
        self.signature(self.formula,'coefCredit',row,3)

    def edit_formula(self,show):
        self.editing = show
        self.main.isVisible = not show
        self.formula.isVisible = show
        self.actions.isVisible = not show
        self.footer.isVisible = not show
        self.command.isOKButtonVisible = not show
        if show:
            if not self.inputs.itemById('applyCoef'):
                self.populate_formula()
            for key,(_,default,_,_) in COEF.items():
                self.inputs.itemById('c_'+key).value = f'{self.coefficients.get(key,default):.12g}'

    def import_dat(self):
        dialog = ac.Application.get().userInterface.createFileDialog()
        dialog.title = '导入翼型坐标文件 · Import airfoil coordinates'
        dialog.filter = '翼型坐标 Airfoils (*.dat);;所有文件 All files (*.*)'
        if dialog.showOpen() != ac.DialogResults.DialogOK:
            return
        path = Path(dialog.filename)
        try:
            if path.suffix.lower() != '.dat' or path.stat().st_size > 524288:
                raise ValueError('请选择不超过 512 KB 的 .dat 文件。 Select a .dat file of 512 KB or less.')
            raw = path.read_bytes()
        except OSError as exc:
            raise ValueError('无法读取文件，请检查路径和权限。 Check the file path and read permissions.') from exc
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin1')
        self.custom = dict(name=path.name,points=parse_dat(text))
        custom_item = self.inputs.itemById('foil').listItems.item(len(self.foils))
        custom_item.name = path.name
        custom_item.isSelected = True


class Created(ac.CommandCreatedEventHandler):
    def notify(self,args):
        global _session
        _active.clear()
        try:
            d = af.Design.cast(ac.Application.get().activeProduct)
            saved,_ = previous(d)
            _session = Editor(args.command,copy.deepcopy(saved or DEFAULT))
            bind(args.command.inputChanged,Changed(),_active)
            bind(args.command.validateInputs,Validate(),_active)
            bind(args.command.execute,Execute(),_active)
            bind(args.command.executePreview,Preview(),_active)
            bind(args.command.destroy,Destroy(),_active)
        except Exception as exc:
            args.command.cancelButtonText = '关闭 · Close'
            args.command.isOKButtonVisible = False
            args.command.commandInputs.addTextBoxCommandInput('error','',
                '无法打开参数面板。 Unable to open the editor.\n'+str(exc),5,True)
            args.command.commandInputs.addTextBoxCommandInput('signature','',CREDIT,1,True)
            ac.Application.get().log(traceback.format_exc())


class Changed(ac.InputChangedEventHandler):
    def notify(self,args):
        e = _session
        if not e or e.suspend:
            return
        key = args.input.id
        if key == 'info' or key.startswith('label_') or key.startswith('c_'):
            return
        if key not in ('previewModel','formula','cancelCoef','resetCoef','applyCoef','upload',
                       'foil','mount','span','root','dihedral','sweep','taper') and not key.startswith('o_'):
            return
        e.suspend = True
        try:
            if key == 'previewModel':
                e.preview_requested = True
            elif key == 'formula':
                e.edit_formula(True)
            elif key == 'cancelCoef':
                e.edit_formula(False)
                e.update()
            elif key == 'resetCoef':
                for k,(_,default,_,_) in COEF.items():
                    e.inputs.itemById('c_'+k).value = f'{default:g}'
            elif key == 'applyCoef':
                from .layout import validate
                coeff = {k:validate(e.value('c_'+k),label,lo,hi) for k,(label,_,lo,hi) in COEF.items()}
                e.coefficients = coeff
                e.edit_formula(False)
                e.update()
            else:
                if key == 'upload':
                    e.import_dat()
                e.update()
        except Exception as exc:
            e.report(exc)
            ac.Application.get().log(traceback.format_exc())
        finally:
            e.suspend = False


class Validate(ac.ValidateInputsEventHandler):
    def notify(self,args):
        try:
            layout(**_session.params())
            args.areInputsValid = not _session.editing
        except Exception:
            args.areInputsValid = False


class Execute(ac.CommandEventHandler):
    def notify(self,args):
        app = ac.Application.get()
        try:
            params = _session.params()
            regenerate(af.Design.cast(app.activeProduct),params)
            app.activeViewport.fit()
        except Exception as exc:
            app.log(traceback.format_exc())
            args.executeFailed = True
            args.executeFailedMessage = '航模生成失败，已请求撤销。 Build failed. Fusion has been asked to undo this operation.\n'+str(exc)


class Preview(ac.CommandEventHandler):
    def notify(self,args):
        e = _session
        if not e or not e.preview_requested:
            args.isValidResult = False
            return
        e.preview_requested = False
        app = ac.Application.get()
        try:
            regenerate(af.Design.cast(app.activeProduct),e.params())
            e.update()
            app.activeViewport.fit()
            args.isValidResult = True
        except Exception as exc:
            app.log(traceback.format_exc())
            e.report('预览生成失败。 Preview failed. '+str(exc))
            args.isValidResult = False


class Destroy(ac.CommandEventHandler):
    def notify(self,args):
        global _session
        _session = None
        _active.clear()
