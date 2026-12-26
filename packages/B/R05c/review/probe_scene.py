"""用自制虚构住宅核对条件图和边缘指标的偏差。图、深度、几何边由同一相机解析求交得到，不是真实建筑。

不联网，不写文件。运行：python -B probe_scene.py（需要 numpy、opencv、Pillow）
"""
from hashlib import sha256

import cv2
import numpy as np
from PIL import Image
import PIL

BOXES = (((0, 0, 0), (10, 8, 6)), ((10, 2, 0), (16, 8, 3.2)))  # 主体与侧翼，米
OPENINGS = ((1.5, 3.5, 1, 2.5), (6, 8, 1, 2.5), (1.5, 3.5, 4, 5.4), (6, 8, 4, 5.4), (4.3, 5.5, 0, 2.3))  # 南立面 x0 x1 z0 z1
SKY, GLASS = (150, 190, 230), (60, 70, 85)
DAY = {"colors": ((120, 135, 95), (200, 190, 175), (170, 120, 90)), "sun": (-0.5, -0.8, 0.9), "boards": True}
RESTYLED = {"colors": ((90, 90, 95), (235, 235, 235), (120, 125, 130)), "sun": (0.9, -0.5, 0.7), "boards": False}
TOLERANCE = 2  # 像素


def hit(origin, rays):
    """最近交点的射线参数和面编号。-1 天空，0 地面，之后每个体量依次为 x、y、z 三个方向的面。"""
    t, face = np.full(rays.shape[:2], np.inf), np.full(rays.shape[:2], -1)
    with np.errstate(all="ignore"):
        ground = -origin[..., 2] / rays[..., 2]
        ok = ground > 1e-6
        t[ok], face[ok] = ground[ok], 0
        for k, (low, high) in enumerate(BOXES):
            a, b = (np.array(low) - origin) / rays, (np.array(high) - origin) / rays
            enter = np.minimum(a, b)
            near, far = np.nanmax(enter, -1), np.nanmin(np.maximum(a, b), -1)
            ok = (near < far) & (near > 1e-6) & (near < t)
            t[ok], face[ok] = near[ok], (1 + 3 * k + np.argmax(enter, -1))[ok]
    return t, face


def render(colors, sun, boards, width=1024, height=683, camera=(18, -16, 1.7), target=(7, 3, 2.8), fov=45):
    """返回图像、沿视线深度（天空为 NaN）、面编号、真几何边。"""
    camera, sun = np.array(camera, float), np.array(sun) / np.linalg.norm(sun)
    front = np.array(target, float) - camera
    front /= np.linalg.norm(front)
    right = np.cross(front, (0, 0, 1))
    right /= np.linalg.norm(right)
    up, scale = np.cross(right, front), height / 2 / np.tan(np.radians(fov) / 2)
    x, y = np.meshgrid((np.arange(width) + .5 - width / 2) / scale, -(np.arange(height) + .5 - height / 2) / scale)
    rays = front + x[..., None] * right + y[..., None] * up  # 与视线点乘为 1，所以 t 就是沿视线深度
    t, face = hit(np.broadcast_to(camera, rays.shape), rays)
    point = camera + np.where(np.isfinite(t), t, 0)[..., None] * rays

    normal, image, label = np.zeros_like(rays), np.full(rays.shape, SKY, float), face.copy()
    normal[face == 0], image[face == 0] = (0, 0, 1), colors[0]
    for k in range(len(BOXES)):
        for axis in range(3):
            m = face == 1 + 3 * k + axis
            normal[m, axis], image[m] = -np.sign(rays[m, axis]), colors[k + 1]
    for j, (x0, x1, z0, z1) in enumerate(OPENINGS):
        m = (face == 2) & (point[..., 0] > x0) & (point[..., 0] < x1) & (point[..., 2] > z0) & (point[..., 2] < z1)
        image[m], label[m] = GLASS, 20 + j
    if boards:  # 侧翼横向木纹，是材质，不是几何
        image[np.isin(face, (4, 5)) & (np.floor(point[..., 2] / .25) % 2 == 0)] *= .72
    blocked, _ = hit(point + normal * 1e-3, np.broadcast_to(sun, rays.shape))
    light = np.where(np.isfinite(blocked), 0, np.clip(normal @ sun, 0, 1))
    image[face >= 0] *= (.4 + .6 * light[face >= 0])[:, None]
    edge = np.zeros(face.shape, bool)
    edge[:, 1:] |= label[:, 1:] != label[:, :-1]
    edge[1:] |= label[1:] != label[:-1]
    return np.clip(image, 0, 255).astype(np.uint8), np.where(face >= 0, t, np.nan), face, edge


def resize(image, width):
    return np.asarray(Image.fromarray(image).resize((width, round(image.shape[0] * width / image.shape[1])), Image.Resampling.LANCZOS))


def shrink(edge, shape):
    y, x = np.nonzero(edge)
    out = np.zeros(shape, bool)
    out[y * shape[0] // edge.shape[0], x * shape[1] // edge.shape[1]] = True
    return out


def canny(rgb):
    """与 R05a 相同：灰度、100/200、孔径 3、L1。"""
    return cv2.Canny(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), 100, 200, apertureSize=3, L2gradient=False) > 0


def distance(mask):
    """每个像素到 mask 最近点的精确欧氏距离。"""
    return cv2.distanceTransform((~mask).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)


def score(found, reference):
    precision = (distance(reference)[found] <= TOLERANCE).mean()
    recall = (distance(found)[reference] <= TOLERANCE).mean()
    return f"精度 {precision:.2f} 召回 {recall:.2f} F1 {2 * precision * recall / (precision + recall):.2f}"


def main():
    image, depth, face, edge = render(**DAY)
    ideal = render(**RESTYLED)[0]
    small = resize(image, 512)
    source, redrawn = canny(small), canny(resize(ideal, 512))
    truth = shrink(edge, source.shape)
    print("版本", cv2.__version__, PIL.__version__, np.__version__, "边缘摘要", sha256(source.tobytes()).hexdigest()[:12])
    print(f"3:2 原图放进正方形，有效内容占 {small.shape[0] / 512:.0%}")
    print("源图 Canny 对真几何边      ", score(source, truth))
    print("理想重绘，以源图 Canny 为参照", score(redrawn, source))
    print("理想重绘，以真几何边为参照  ", score(redrawn, truth))
    print("照抄源图，以源图 Canny 为参照", score(source, source))
    print("照抄源图，以真几何边为参照  ", score(source, truth))
    # 与 R05b 相同：倒数线性归一，近白远黑，范围取全部有效像素
    near, far = np.nanmin(depth), np.nanmax(depth)
    gray = (1 / depth - 1 / far) / (1 / near - 1 / far) * 255
    print(f"深度 {near:.1f}–{far:.0f} m，主体在 {np.nanmin(depth[face > 0]):.1f}–{np.nanmax(depth[face > 0]):.1f} m，"
          f"灰度 {gray[face > 0].min():.0f}–{gray[face > 0].max():.0f}")
    print(f"内容下缘的深度灰度均值 {np.nanmean(gray[-1]):.0f}，紧邻的留边为 0")


if __name__ == "__main__":
    main()
