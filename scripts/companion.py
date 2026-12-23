"""SeerCompanion offline skin editor. Only reads user-selected bundles."""
import copy
import hashlib
from pathlib import Path


class SkinError(Exception):
    pass


def md5(data):
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def _unity():
    import UnityPy
    return UnityPy


def swap_model(data: bytes, source_path: str, target_path: str, target_bundle: str) -> bytes:
    env = _unity().load(data)
    source_path, target_path = source_path.lower(), target_path.lower()
    for obj in env.objects:
        if obj.type.name != 'AssetBundle':
            continue
        tree = obj.read_typetree()
        containers = tree['m_Container']
        lookup = {name.lower(): (name, info) for name, info in containers}
        if source_path not in lookup:
            continue
        if target_path in lookup:
            target_name = lookup[target_path][0]
            source_info = lookup[source_path][1]
            tree['m_Container'] = [(n, source_info if n == target_name else info) for n, info in containers]
        else:
            tree['m_Container'] = [(target_path if n.lower() == source_path else n, info)
                                   for n, info in containers]
            tree['m_Name'] = target_bundle
            old_cab = next((n for n in env.file.files if n.startswith('CAB-')), None)
            if old_cab:
                new_cab = 'CAB-' + md5(('swap:' + target_path).encode())
                rename = {}
                for name, item in list(env.file.files.items()):
                    if name.startswith('CAB-'):
                        new_name = new_cab + name[36:]
                        rename[name] = new_name
                        del env.file.files[name]
                        if getattr(item, 'name', None) == name:
                            item.name = new_name
                        env.file.files[new_name] = item
                for resource in env.objects:
                    if resource.type.name not in ('Texture2D', 'Mesh', 'AudioClip', 'VideoClip'):
                        continue
                    other = resource.read_typetree()
                    stream = other.get('m_StreamData')
                    if stream and stream.get('path'):
                        for old_name, new_name in sorted(rename.items(), key=lambda kv: -len(kv[0])):
                            stream['path'] = stream['path'].replace(old_name, new_name)
                        resource.save_typetree(other)
        obj.save_typetree(tree)
        result = env.file.save(packer='lz4')
        # Check the serialized output, not merely the in-memory changes.
        check = _unity().load(result)
        if not any(o.type.name == 'AssetBundle' and
                   any(n.lower() == target_path for n, _ in o.read_typetree()['m_Container'])
                   for o in check.objects):
            raise SkinError('模型包重读校验失败')
        return result
    raise SkinError('来源模型包缺少资源路径：' + source_path)


def swap_head(source: bytes, target: bytes, source_name: str, target_name: str) -> bytes:
    from UnityPy.streams.EndianBinaryReader import EndianBinaryReader_Memoryview
    source_env, target_env = _unity().load(source), _unity().load(target)

    def find(env, typename, name):
        for obj in env.objects:
            if obj.type.name == typename:
                tree = obj.read_typetree()
                if tree.get('m_Name') == name:
                    return obj, tree
        raise SkinError(f'头像包缺少 {typename}：{name}')

    _, st = find(source_env, 'Texture2D', source_name)
    texture, tt = find(target_env, 'Texture2D', target_name)
    ss, ts = st['m_StreamData'], tt['m_StreamData']
    sr = source_env.file.files[ss['path'].split('/')[-1]].bytes
    if ss['offset'] < 0 or ss['size'] <= 0 or ss['offset']+ss['size'] > len(sr):
        raise SkinError('来源头像纹理范围不合法')
    pixels = sr[ss['offset']:ss['offset']+ss['size']]
    resource_name = ts['path'].split('/')[-1]
    reader = target_env.file.files[resource_name]
    buf = bytearray(reader.bytes)
    if ts['offset'] < 0 or ts['size'] < 0 or ts['offset']+ts['size'] > len(buf):
        raise SkinError('目标头像纹理范围不合法')
    same_grid = all((st[k]+3)//4 == (tt[k]+3)//4 for k in ('m_Width', 'm_Height'))
    if same_grid and st['m_TextureFormat'] == tt['m_TextureFormat'] and ss['size'] == ts['size']:
        buf[ts['offset']:ts['offset']+ts['size']] = pixels
    else:
        for k in ('m_Width', 'm_Height', 'm_TextureFormat'):
            tt[k] = st[k]
        tt['m_StreamData'] = dict(path=ts['path'], offset=len(buf), size=len(pixels))
        buf.extend(pixels)
        texture.save_typetree(tt)
    new_reader = EndianBinaryReader_Memoryview(bytes(buf))
    new_reader.flags = reader.flags
    target_env.file.files[resource_name] = new_reader
    try:
        _, source_sprite = find(source_env, 'Sprite', source_name)
        sprite, target_sprite = find(target_env, 'Sprite', target_name)
    except SkinError:
        pass  # Some clients only ship a Texture2D for this asset.
    else:
        rd = copy.deepcopy(source_sprite['m_RD'])
        rd['texture'] = dict(m_FileID=0, m_PathID=texture.path_id)
        for k in ('m_Rect', 'm_Offset', 'm_Border', 'm_Pivot', 'm_Extrude', 'm_IsPolygon'):
            target_sprite[k] = copy.deepcopy(source_sprite[k])
        target_sprite['m_RD'] = rd
        sprite.save_typetree(target_sprite)
    result = target_env.file.save(packer='lz4')
    _, check = find(_unity().load(result), 'Texture2D', target_name)
    if check['m_TextureFormat'] != st['m_TextureFormat']:
        raise SkinError('头像包重读校验失败')
    return result


def entries(data, mode):
    env = _unity().load(data)
    if mode == "头像":
        return [o.read_typetree()["m_Name"] for o in env.objects if o.type.name == "Texture2D"]
    return [key for key in env.container if key.lower().endswith(".prefab")]


def export(mode, source, target, output, choose):
    src, dst = Path(source).read_bytes(), Path(target).read_bytes()

    def select(data, label):
        names = entries(data, mode)
        if not names:
            raise SkinError(label + "包没有可用的" + mode)
        if len(names) == 1:
            return names[0]
        name = choose(label, names)
        if name not in names:
            raise SkinError("未选择有效条目")
        return name

    a, b = select(src, "来源"), select(dst, "目标")
    if mode == "头像":
        result = swap_head(src, dst, a, b)
    else:
        env = _unity().load(dst)
        bundle = next(o.read_typetree()["m_Name"] for o in env.objects
                      if o.type.name == "AssetBundle")
        result = swap_model(src, a, b, bundle)
    with Path(output).open("xb") as f:
        f.write(result)


def main():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog

    root = tk.Tk()
    root.title("SeerCompanion · 离线换肤")
    frame = ttk.Frame(root, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="将来源外观导出为目标资源包", font=("", 15)).pack(anchor="w")
    ttk.Label(frame, text="只处理本地副本，不安装到游戏。请选择两个同类资源包。").pack(pady=10)
    mode = tk.StringVar(value="模型")
    ttk.Combobox(frame, textvariable=mode, values=["模型", "头像"], state="readonly").pack(anchor="w")
    paths = []
    for label in ["来源外观", "目标精灵"]:
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=8)
        path = tk.StringVar()
        paths.append(path)
        ttk.Entry(row, textvariable=path, width=52).pack(side="left")
        ttk.Button(row, text=label, command=lambda p=path, l=label:
                   p.set(filedialog.askopenfilename(title=l) or p.get())).pack(side="right")

    def choose(label, names):
        idx = simpledialog.askinteger(label, "输入条目序号\n" + "\n".join(
            f"{i}. {name}" for i, name in enumerate(names, 1)), minvalue=1, maxvalue=len(names))
        return names[idx-1] if idx else None

    def run():
        if not all(Path(p.get()).is_file() for p in paths):
            return messagebox.showwarning("请选择文件", "请先选择来源和目标资源包")
        out = filedialog.asksaveasfilename(title="导出到新文件", defaultextension=".bundle")
        if not out:
            return
        try:
            export(mode.get(), paths[0].get(), paths[1].get(), out, choose)
        except FileExistsError:
            messagebox.showerror("文件已存在", "请选择新文件名，原文件不会被覆盖。")
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc))
        else:
            messagebox.showinfo("导出完成", out)

    ttk.Button(frame, text="导出新资源包", command=run).pack(pady=10)
    root.mainloop()


if __name__ == "__main__":
    main()