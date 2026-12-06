use wgpu::{BufferUsages, TextureFormat, util::DeviceExt};

use crate::display_hdr::DisplayHDR;

#[repr(u32)]
#[derive(Copy, Clone, Eq, PartialEq)]
pub enum ToneMapMode {
    Off = 0,
    Neutwo = 1,
    GranTurismo7 = 2,
    Reinhard = 3,
    Aces = 4,
    Bt2390 = 7,
}

impl ToneMapMode {
    const ORDER: [Self; 6] = [
        ToneMapMode::Off,
        ToneMapMode::Bt2390,
        ToneMapMode::Neutwo,
        ToneMapMode::GranTurismo7,
        ToneMapMode::Reinhard,
        ToneMapMode::Aces,
    ];

    pub fn cycle(self, offset: isize) -> Self {
        let index = Self::ORDER
            .iter()
            .position(|mode| *mode == self)
            .expect("tone map mode must be present in cycle order");
        let next_index = (index as isize + offset).rem_euclid(Self::ORDER.len() as isize) as usize;
        Self::ORDER[next_index]
    }
}

#[repr(C)]
#[derive(Copy, Clone, Default)]
struct ShaderParams {
    exposure: f32,
    sdr_white_nits: f32,
    peak_luma_nits: f32,
    nits_to_output_scale: f32,
    tone_map_mode: u32,
    is_yuv: u32,
    image_width: f32,
    image_height: f32,
    view_width: f32,
    view_height: f32,
    black_level: f32,
}

fn shader_params_as_bytes(params: &ShaderParams) -> &[u8] {
    // Reinterpret packed uniform as bytes for queue upload.
    unsafe {
        core::slice::from_raw_parts(
            (params as *const ShaderParams).cast::<u8>(),
            core::mem::size_of::<ShaderParams>(),
        )
    }
}

pub struct RenderPipelineState {
    bind_group: wgpu::BindGroup,
    render_pipeline: wgpu::RenderPipeline,
    params_buffer: wgpu::Buffer,
    pub hdr: DisplayHDR,
    pub exposure: f32,
    /// Subtracted from every image value before exposure (image units).
    pub black_level: f32,
    pub tone_map_mode: ToneMapMode,
    is_yuv: u32,
    image_size: [u32; 2],
    /// Size of the render target in pixels.
    pub viewport: [u32; 2],
}

impl RenderPipelineState {
    pub fn new(
        device: &wgpu::Device,
        surface_format: TextureFormat,
        debug_format: TextureFormat,
        r_view: &wgpu::TextureView,
        g_view: &wgpu::TextureView,
        b_view: &wgpu::TextureView,
        is_yuv: bool,
        image_size: [u32; 2],
        viewport: [u32; 2],
    ) -> Self {
        let bind_group_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("rgb-texture-bind-group-layout"),
            entries: &[
                wgpu::BindGroupLayoutEntry {
                    binding: 0,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Texture {
                        multisampled: false,
                        view_dimension: wgpu::TextureViewDimension::D2,
                        sample_type: wgpu::TextureSampleType::Float { filterable: true },
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 1,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Texture {
                        multisampled: false,
                        view_dimension: wgpu::TextureViewDimension::D2,
                        sample_type: wgpu::TextureSampleType::Float { filterable: true },
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 2,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Texture {
                        multisampled: false,
                        view_dimension: wgpu::TextureViewDimension::D2,
                        sample_type: wgpu::TextureSampleType::Float { filterable: true },
                    },
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 3,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Sampler(wgpu::SamplerBindingType::Filtering),
                    count: None,
                },
                wgpu::BindGroupLayoutEntry {
                    binding: 4,
                    visibility: wgpu::ShaderStages::FRAGMENT,
                    ty: wgpu::BindingType::Buffer {
                        ty: wgpu::BufferBindingType::Uniform,
                        has_dynamic_offset: false,
                        min_binding_size: None,
                    },
                    count: None,
                },
            ],
        });
        // Trilinear: bilinear within a mip level, blended between the two nearest levels.
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            mag_filter: wgpu::FilterMode::Linear,
            min_filter: wgpu::FilterMode::Linear,
            mipmap_filter: wgpu::MipmapFilterMode::Linear,
            ..Default::default()
        });
        let params_buffer = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
            label: Some("shader-params-buffer"),
            contents: shader_params_as_bytes(&ShaderParams::default()),
            usage: BufferUsages::UNIFORM | BufferUsages::COPY_DST,
        });

        let bind_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("rgb-texture-bind-group"),
            layout: &bind_group_layout,
            entries: &[
                wgpu::BindGroupEntry {
                    binding: 0,
                    resource: wgpu::BindingResource::TextureView(r_view),
                },
                wgpu::BindGroupEntry {
                    binding: 1,
                    resource: wgpu::BindingResource::TextureView(g_view),
                },
                wgpu::BindGroupEntry {
                    binding: 2,
                    resource: wgpu::BindingResource::TextureView(b_view),
                },
                wgpu::BindGroupEntry {
                    binding: 3,
                    resource: wgpu::BindingResource::Sampler(&sampler),
                },
                wgpu::BindGroupEntry {
                    binding: 4,
                    resource: params_buffer.as_entire_binding(),
                },
            ],
        });
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("r-to-rgb-shader"),
            source: wgpu::ShaderSource::Wgsl(include_str!("r_to_rgb.wgsl").into()),
        });
        let pipeline_layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("r-to-rgb-pipeline-layout"),
            bind_group_layouts: &[Some(&bind_group_layout)],
            immediate_size: 0,
        });
        let render_pipeline = device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
            label: Some("r-to-rgb-pipeline"),
            layout: Some(&pipeline_layout),
            cache: None,
            vertex: wgpu::VertexState {
                module: &shader,
                entry_point: Some("vs_main"),
                buffers: &[],
                compilation_options: wgpu::PipelineCompilationOptions::default(),
            },
            fragment: Some(wgpu::FragmentState {
                module: &shader,
                entry_point: Some("fs_main"),
                targets: &[
                    Some(wgpu::ColorTargetState {
                        format: surface_format,
                        blend: Some(wgpu::BlendState::REPLACE),
                        write_mask: wgpu::ColorWrites::ALL,
                    }),
                    Some(wgpu::ColorTargetState {
                        format: debug_format,
                        blend: None,
                        write_mask: wgpu::ColorWrites::ALL,
                    }),
                ],
                compilation_options: wgpu::PipelineCompilationOptions::default(),
            }),
            primitive: wgpu::PrimitiveState::default(),
            depth_stencil: None,
            multisample: wgpu::MultisampleState::default(),
            multiview_mask: None,
        });

        Self {
            bind_group,
            render_pipeline,
            params_buffer,
            tone_map_mode: ToneMapMode::Off,
            hdr: DisplayHDR::default(),
            exposure: 1.,
            black_level: 0.,
            is_yuv: is_yuv as u32,
            image_size,
            viewport,
        }
    }

    /// Where the image sits in the viewport: scaled to fit, aspect ratio kept, centered.
    /// Returns (top-left corner, size) in pixels. Must match `fit_uv` in the shader.
    fn image_rect(&self) -> ([f32; 2], [f32; 2]) {
        let [iw, ih] = self.image_size.map(|v| v as f32);
        let [vw, vh] = self.viewport.map(|v| v as f32);
        let scale = (vw / iw).min(vh / ih);
        let size = [iw * scale, ih * scale];
        ([(vw - size[0]) / 2.0, (vh - size[1]) / 2.0], size)
    }

    /// Converts a viewport position (pixels) to image UV, or None outside the image.
    pub fn window_to_image_uv(&self, x: f32, y: f32) -> Option<[f32; 2]> {
        let (origin, size) = self.image_rect();
        let uv = [(x - origin[0]) / size[0], (y - origin[1]) / size[1]];
        uv.iter().all(|v| (0.0..=1.0).contains(v)).then_some(uv)
    }

    pub fn update_shader_params(&self, queue: &wgpu::Queue) {
        let params = ShaderParams {
            exposure: self.exposure,
            tone_map_mode: self.tone_map_mode as u32,
            peak_luma_nits: self.hdr.peak_luma_nits,
            sdr_white_nits: self.hdr.sdr_white_nits,
            nits_to_output_scale: self.hdr.nits_to_output_scale,
            is_yuv: self.is_yuv,
            image_width: self.image_size[0] as f32,
            image_height: self.image_size[1] as f32,
            view_width: self.viewport[0] as f32,
            view_height: self.viewport[1] as f32,
            black_level: self.black_level,
        };
        queue.write_buffer(&self.params_buffer, 0, shader_params_as_bytes(&params));
    }

    pub fn render<'a>(&'a self, pass: &mut wgpu::RenderPass<'a>) {
        pass.set_pipeline(&self.render_pipeline);
        pass.set_bind_group(0, &self.bind_group, &[]);
        pass.draw(0..3, 0..1);
    }
}
