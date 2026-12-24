# SketchUp 替身，仅供 test_export_sketchup.py 使用。按官方文档的签名手写，不能代替真实宿主。
# 参数：导出文件夹 图片文件夹 逻辑像素倍率（0 表示 2025 以前的版本） 已有物件数
OUT, IMAGES, SCALE, EXISTING = ARGV[0], ARGV[1], ARGV[2].to_f, ARGV[3].to_i
W, H = 1599, 901
Vec = Struct.new(:x, :y, :z)

module Sketchup
  class Camera
    attr_reader :eye, :target, :up
    attr_accessor :fov, :height

    def initialize(eye, target, up, perspective = true, fov = 30.0)
      @eye, @target, @up = [eye, target, up].map { |p| Vec.new(*p.map(&:to_f)) }
      @perspective, @fov, @height = perspective, fov, nil
    end

    def perspective?; @perspective; end
    def is_2d?; false; end
    def fov_is_height?; true; end
    def aspect_ratio; 0.0; end
  end

  class View
    attr_accessor :camera

    def vpwidth; SCALE.zero? ? W : W / SCALE; end
    def vpheight; SCALE.zero? ? H : H / SCALE; end
    def refresh; self; end

    def write_image(options)
      raise '尺寸不符' unless [options[:width], options[:height]] == [W, H]

      name = camera.perspective? ? 'SU-P.png' : 'SU-O.png'
      File.binwrite(options[:filename], File.binread(File.join(IMAGES, name)))
      true
    end

    def screen_coords(point)
      cross = ->(a, b) { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
      dot = ->(a, b) { a.zip(b).sum { |u, v| u * v } }
      unit = ->(a) { a.map { |v| v / Math.sqrt(dot.(a, a)) } }
      eye = camera.eye.to_a
      front = unit.(camera.target.to_a.zip(eye).map { |a, b| a - b })
      right = unit.(cross.(front, camera.up.to_a))
      ray = point.zip(eye).map { |a, b| a - b }
      half = camera.perspective? ? Math.tan(camera.fov * Math::PI / 360) * dot.(ray, front) : camera.height / 2
      k = vpheight / 2.0 / half
      Vec.new(vpwidth / 2.0 + k * dot.(ray, right), vpheight / 2.0 - k * dot.(ray, cross.(right, front)), 0)
    end
  end

  if SCALE.positive?
    class View
      def device_width; W; end
      def device_height; H; end
    end
  end

  class Face
    def normal; Vec.new(0, 0, @up ? 1 : -1); end
    def reverse!; @up = true; end
    def pushpull(height); raise '方向错误' unless @up && height.positive?; end
  end

  class Entities
    def length; EXISTING; end
    def add_group; self; end
    def entities; self; end
    def add_face(*points); raise '须为四点' unless points.length == 4; Face.new; end
  end

  class Model
    def entities; @entities ||= Entities.new; end
    def active_view; @view ||= View.new; end
    def start_operation(*) = true
    def commit_operation = true
    def save_copy(path) = File.binwrite(path, 'model').positive?
  end

  def self.active_model; @model ||= Model.new; end
  def self.version; '替身'; end
end

load File.join(__dir__, 'export_sketchup.rb')
ArchFlowExport.run(OUT)
