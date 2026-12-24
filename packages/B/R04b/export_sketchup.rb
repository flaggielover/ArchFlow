# 在 SketchUp 中生成自制住宅，导出透视和平行两张场景图及说明。
# 只能在空白模型里运行，步骤见 Export.md。需要 SketchUp 2017 以上。
# 尚未在真实 SketchUp 中运行过。
require 'digest'
require 'json'

module ArchFlowExport
  TOOL = { 'name' => 'archflow-export-sketchup', 'version' => '0.1' }.freeze
  # 自制住宅，英寸，每项为一个长方体的两个对角。门洞在南墙 x 94 到 130，左右不对称
  BOXES = [
    [[0, 0, 0], [94, 8, 232]], [[130, 0, 0], [450, 8, 232]], [[94, 0, 84], [130, 8, 232]],
    [[0, 372, 0], [450, 380, 232]], [[0, 8, 0], [8, 372, 232]], [[442, 8, 0], [450, 372, 232]],
    [[0, 0, 232], [450, 380, 240]]
  ].freeze
  # 与 W710-Prep 的 projection.csv 相同
  POINTS = { 'A1 东南地面角' => [450, 0, 0], 'A2 西南屋顶角' => [0, 0, 240],
             'A3 门洞顶角' => [130, 0, 84], 'A4 东北屋顶角' => [450, 380, 240] }.freeze
  EYE = [465, -386, 588].freeze
  AIM = [225, 190, 120].freeze
  VIEWS = [['PERSP', true, 'perspective'], ['PARALLEL', false, 'axon']].freeze

  def self.build(model)
    model.start_operation('ArchFlow 自制住宅', true)
    BOXES.each do |a, b|
      entities = model.entities.add_group.entities
      face = entities.add_face([a[0], a[1], a[2]], [b[0], a[1], a[2]], [b[0], b[1], a[2]], [a[0], b[1], a[2]])
      face.reverse! if face.normal.z < 0
      face.pushpull(b[2] - a[2])
    end
    model.commit_operation
  end

  def self.write(folder, name, data)
    File.binwrite(File.join(folder, name), JSON.pretty_generate(data))
  end

  # 视口的物理像素。2025.0 起 vpwidth 改为逻辑像素，另有 device_width
  def self.pixels(view)
    return [view.device_width.to_i, view.device_height.to_i] if view.respond_to?(:device_width)

    [view.vpwidth.to_i, view.vpheight.to_i]
  end

  # 只读回宿主的实际值，不写预设值
  def self.describe(view, size, name, perspective, view_type, batch, model_sha256)
    camera = view.camera
    raise '投影类型没有设成功' unless camera.perspective? == perspective

    pixel_size = { 'width' => size[0], 'height' => size[1] }
    { 'sketchup_version' => Sketchup.version, 'exporter' => TOOL, 'scene_name' => name, 'view_type' => view_type,
      'source_model_sha256' => model_sha256, 'export_batch' => batch, 'image_size' => pixel_size, 'viewport_size' => pixel_size,
      'perspective' => perspective, 'is_2d' => camera.is_2d?, 'aspect_ratio' => camera.aspect_ratio.to_f,
      'eye' => camera.eye.to_a.map(&:to_f), 'target' => camera.target.to_a.map(&:to_f), 'up' => camera.up.to_a.map(&:to_f),
      'fov' => perspective ? camera.fov.to_f : nil, 'fov_is_height' => perspective ? camera.fov_is_height? : nil,
      'height' => perspective ? nil : camera.height.to_f }
  end

  def self.run(folder)
    model = Sketchup.active_model
    raise '请选择一个已存在的空文件夹' unless File.directory?(folder) && (Dir.entries(folder) - %w[. ..]).empty?
    raise '请在空白模型中运行。模板自带的人物也要先删除' unless model.entities.length.zero?

    build(model)
    path = File.join(folder, 'house.skp')
    raise '模型没有保存成功' unless model.save_copy(path)

    model_sha256 = Digest::SHA256.file(path).hexdigest
    batch = Time.now.utc.strftime('SU-%Y%m%dT%H%M%SZ')
    view = model.active_view
    registrations = { 'files' => { 'house.skp' => model_sha256 } }
    VIEWS.each do |name, perspective, view_type|
      camera = Sketchup::Camera.new(EYE, AIM, [0, 0, 1], perspective)
      perspective ? camera.fov = 45.0 : camera.height = 640.0
      view.camera = camera
      view.refresh
      size = pixels(view)
      image = File.join(folder, "#{name}.png")
      # 与视口同尺寸，避免遮幅或视野改变
      ok = view.write_image(filename: image, width: size[0], height: size[1], antialias: true, transparent: false)
      raise '截图失败' unless ok

      k = size[0] / view.vpwidth.to_f
      shown = POINTS.values.map { |p| view.screen_coords(p) }.map { |p| p && [p.x.to_f * k, p.y.to_f * k] }
      write(folder, "#{name}.view.json",
            'format' => 'archflow-view-export/1', 'host' => 'sketchup',
            'description' => describe(view, size, name, perspective, view_type, batch, model_sha256),
            'world' => POINTS.map { |label, p| { 'label' => label, 'world' => p } },
            # 宿主自己算出的位置，只作对照，不能当作图上量得的定位点
            'host_points' => shown)
      registrations[name] = { 'ref' => "#{batch}/#{name}", 'sha256' => Digest::SHA256.file(image).hexdigest, 'view_name' => name,
                              'export_batch' => batch, 'registered_at' => Time.now.utc.strftime('%Y-%m-%dT%H:%M:%SZ') }
      registrations['files']["#{name}.view.json"] = Digest::SHA256.file(File.join(folder, "#{name}.view.json")).hexdigest
    end
    write(folder, 'registration.json', registrations)
    write(folder, 'measured.json', VIEWS.map { |v| [v[0], POINTS.keys.map { |label| [label, nil] }.to_h] }.to_h)
    puts "OK #{batch}"
  end
end
