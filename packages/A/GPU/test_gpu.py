"""CPU only. Never start a cloud job or read any credentials."""
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import numpy as np
from PIL import Image
from packages.A.GPU import analysis as q, weights as w, preflight as pe, run


def synthetic():
    cfg=q.config(q.HERE/'technical.json')
    base=dict(synthetic=False,environment='fixture',config=q.CONFIG_SHA,inputs='fixture',weights='x',
              scheduler='Euler',noise='n',initial='a',latent='l',embedding='e',script='s',
              fraction=.8,phase='smoke',steps=12,status='ok',total_s=1,denoise_s=.4,
              peak_reserved=3,peak_allocated=2,telemetry=[{'gpu_pct':3}])
    return [dict(base,scheduler_raw=q.sha(b'ab' if k=='N' else b'ba'),scheduler_defaults=['a','b'] if k=='N' else ['b','a'],
                 output=q.sha(k.encode()),arm=k,run=r,condition=run.CONTROL[k],control=None if k=='N' else cfg['control'])
            for k in 'NCD' for r in cfg['passes']]


class Protocol(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)

    def test_config_frozen(self):
        p=self.path/'test.json'
        raw=(q.HERE/'technical.json').read_bytes()
        p.write_bytes(raw)
        self.assertEqual(q.config(p)['seed'],42)
        p.write_bytes(raw.replace(b'42',b'-1'))
        self.assertRaises(ValueError,q.config,p)

    def test_deadline(self):
        run.reserve(time.time()+120)
        for remaining in (-1,0,59,11000):
            self.assertRaises(ValueError,run.reserve,time.time()+remaining)

    def test_weight_manifest(self):
        rows=w.files()
        self.assertEqual(sum(bool(r['sha256']) for r in rows),6)
        self.assertEqual(len({r['revision'] for r in rows}),3)
        self.assertEqual(len({w.target(self.path,r) for r in rows}),26)
        self.assertRaises(ValueError,w.target,self.path,dict(rows[0],path='../../a'))

    def test_model_missing(self):
        self.assertRaises(FileNotFoundError,w.verify,self.path)

    def test_corrupt_blob(self):
        path=self.path/'tiny'
        path.write_bytes(b'abc')
        row={'bytes':3,'blob':'f2ba8f84ab5c1bce84a7b441cb1959cfc7093b7f','sha256':''}
        self.assertEqual(w.digest(path,row),q.sha(b'abc'))
        path.write_bytes(b'bad')
        self.assertRaises(ValueError,w.digest,path,row)
        self.assertRaises(ValueError,w.digest,path,dict(row,sha256=q.sha(b'abc')))

    def test_bad_gpu(self):
        gpu=Mock()
        gpu.cuda.is_available.return_value=False
        self.assertRaises(ValueError,pe.cuda_probe,gpu)
        gpu.cuda.is_available.return_value=True
        gpu.cuda.device_count.return_value=2
        self.assertRaises(ValueError,pe.cuda_probe,gpu)
        gpu.cuda.device_count.return_value=1
        gpu.__version__='2.6.0+cpu'
        self.assertRaises(ValueError,pe.cuda_probe,gpu)

    def test_missing_inventory(self):
        self.assertRaises(ValueError,pe.validate,{'mounted':False})

    def test_distances(self):
        x=np.zeros((24,24),np.uint8)
        x[3:14,4]=255
        self.assertEqual(q.metrics(x,x)['f1'],1)
        y=np.roll(x,3,axis=1)
        self.assertAlmostEqual(q.metrics(x,y)['chamfer_px'],3)
        self.assertEqual(q.metrics(x,y)['f1'],0)
        self.assertEqual(q.metrics(x,y,3)['f1'],1)
        self.assertIsNone(q.metrics(x,x*0)['recall'])
        self.assertRaises(ValueError,q.metrics,x,y,-1)
        self.assertRaises(ValueError,q.metrics,x,y[:5])

    def test_precision_recall(self):
        x=np.zeros((24,24),np.uint8)
        x[4,4]=255
        y=x.copy()
        y[18,18]=255
        result=q.metrics(x,y)
        self.assertEqual(result['precision'],.5)
        self.assertEqual(result['recall'],1)
        self.assertAlmostEqual(result['f1'],2/3)

    def test_pair_rejection(self):
        rows=synthetic()
        q.validate(rows)
        self.assertRaises(ValueError,q.validate,rows[:-1])
        for key,value in [('phase','paired'),('status','failed'),('steps',11),('noise','other'),
                          ('initial','other'),('synthetic',True),('condition','depth'),('control',None),
                          ('environment','other'),('peak_allocated',5),('arm','N'),('telemetry',[])]:
            bad=copy.deepcopy(rows)
            bad[2][key]=value
            self.assertRaises(ValueError,q.validate,bad)

    def test_scheduler_evidence_is_per_worker(self):
        q.validate(synthetic())
        for key,value in [('scheduler_raw','0'*64),('scheduler_defaults',['a','b'])]:
            for k in (2,3):
                rows=synthetic()
                rows[k][key]=value
                self.assertRaises(ValueError,q.validate,rows)
                del rows[k][key]
                self.assertRaises(ValueError,q.validate,rows)
        for value in (None,['a','a'],['a',1],['a','c']):
            rows=synthetic()
            for row in rows[-2:]:
                row['scheduler_defaults']=value
            self.assertRaises(ValueError,q.validate,rows)

    def test_scheduler_order_and_raw_digest_must_correspond(self):
        for field in ('scheduler_raw','scheduler_defaults'):
            rows=synthetic()
            for row in rows[2:4]:
                row[field]=rows[0][field]
            self.assertRaisesRegex(ValueError,'conflicting scheduler',q.validate,rows)

    def test_first_probe_failure_has_distinct_cause(self):
        receipt=dict(time=1,status='probe_ok')
        row=dict(start=1800,stage='preprocess')
        run.check_first_probe(receipt,row)
        self.assertNotIn('failure',row)
        row.update(start=1801)
        self.assertRaises(ValueError,run.check_first_probe,receipt,row)
        self.assertEqual((row['failure'],row['stage']),('preflight_expired','preflight'))

    def test_probe_expires_during_verification(self):
        receipt=dict(status='probe_ok',time=100)
        self.assertRaises(ValueError,run.fresh_probe,receipt,1900)
        with patch.object(run.time,'time',side_effect=[1899.9,1900,99]):
            run.fresh_probe(receipt)
            for _ in range(2):
                self.assertRaises(ValueError,run.fresh_probe,receipt)

    def test_failure_denominator(self):
        run.append(self.path,dict(status='failed',failure='cuda_oom'))
        self.assertRaises(ValueError,q.export,self.path,{})
        self.assertEqual(json.loads((self.path/'counts.json').read_text())['oom'],1)
        self.assertFalse((self.path/'metrics.json').exists())

    def test_pixel_checks(self):
        d=self.path
        a=np.full((512,512,3),255,np.uint8)
        a[100:300,150:300]=0
        c=np.zeros(a.shape[:2],np.uint8)
        c[64:448]=q.edges(a[64:448])
        self.assertTrue(c.any())
        self.assertFalse(c[:64].any())
        imgs=dict(input=a,canny=c,depth=c,mask=c)
        data=dict(sample='AF-H02',scope='technical-only',resolution=512,
                  use_until='2099-01-01T00:00:00+00:00',depth_source='same-camera CPU projection, axial mm',
                  near=10,far=20,canny=[100,200],valid_pixels=int((c>0).sum()),files={})
        def write():
            for k,v in imgs.items():
                path=d/(k+'.png')
                Image.fromarray(v).save(path)
                data['files'][k]=q.sha(path.read_bytes())
            p=d/'input.json'
            p.write_text(json.dumps(data))
            return q.sha(p.read_bytes())
        digest=write()
        self.assertRaises(ValueError,q.inputs,d,digest)
        imgs['mask']=c.copy()
        imgs['mask'][150,175]=255
        data['valid_pixels']+=1
        digest=write()
        q.inputs(d,digest)
        for key in ('mask','canny','depth'):
            tmp=imgs[key]
            imgs[key]=np.roll(tmp,4,axis=1)
            self.assertRaises(ValueError,q.inputs,d,write())
            imgs[key]=tmp
        data['use_until']='2020-01-01T00:00:00+00:00'
        self.assertRaises(ValueError,q.inputs,d,write())
        self.assertRaises(ValueError,q.inputs,d,'0'*64)

    def test_restore_roundtrip(self):
        from packages.A.GPU.restore_check import restore,snapshot
        src=self.path/'src'
        src.mkdir()
        (src/'attempts.jsonl').write_text('{"synthetic":true}\n')
        Image.new('L',(3,2)).save(src/'mask.png')
        out=self.path/'copy'
        log=self.path/'sha.json'
        baseline=self.path/'baseline.json'
        digest=snapshot(src,baseline)
        self.assertEqual(restore(src,out,log,baseline,digest),2)
        self.assertRaises(FileExistsError,restore,src,out,log,baseline,digest)
        self.assertRaises(ValueError,restore,src,src/'nested',self.path/'other.json',baseline,digest)

    def test_missing_corrupt_extra_and_replaced_baseline(self):
        from packages.A.GPU.restore_check import restore,snapshot
        src=self.path/'source'
        src.mkdir()
        (src/'keep').write_bytes(b'keep')
        (src/'file').write_bytes(b'good')
        baseline=self.path/'manifest'
        digest=snapshot(src,baseline)
        target=self.path/'new'
        def reject():
            self.assertRaises(ValueError,restore,src,target,self.path/'result',baseline,digest)
            self.assertFalse(target.exists())
        (src/'file').write_bytes(b'evil')
        reject()
        (src/'file').rename(src/'wrong')
        reject()
        (src/'file').write_bytes(b'good')
        reject()
        (src/'wrong').rename(self.path/'outside')
        baseline.write_bytes(b'{}')
        reject()

    def test_exp_simulation_only(self):
        from packages.A.GPU.exp_audit import slots,check_events
        events=[dict(arm=a,run_phase=p,seed=s,run_id=str(i),env_ref='fixture',
                     status='succeeded',mode='simulation',output_valid=True)
                for i,(a,p,s) in enumerate(slots())]
        check_events(events)
        for k,v in [('seed',41),('mode','real'),('run_id','1'),('env_ref','other'),
                    ('arm','depth'),('status','failed'),('output_valid',False)]:
            self.assertRaises(ValueError,check_events,[dict(events[0],**{k:v}),*events[1:]])

    def test_identical_arms(self):
        rows=synthetic()
        rows[4]['output']=rows[0]['output']
        self.assertRaises(ValueError,q.validate,rows)


    def test_no_automatic_download(self):
        self.assertRaises(ValueError,w.fetch,self.path,time.time()-1)
        self.assertEqual(list(self.path.iterdir()),[])

    def test_configuration_arms(self):
        cfg=q.config(q.HERE/'technical.json')
        self.assertEqual(cfg['order'],list(run.CONTROL))
        self.assertEqual(cfg['passes'],['cold','warm'])
        self.assertEqual(cfg['canny'],[100,200])
        self.assertEqual(cfg['tiles'],[512,64])

    def test_no_empty_metrics(self):
        empty=np.zeros((5,5),dtype=np.uint8)
        self.assertEqual(q.metrics(empty,empty)['status'],'empty')

    def test_model_digest(self):
        path=self.path/'a'
        path.write_bytes(b'abc')
        row={'bytes':3,'sha256':q.sha(b'abc')}
        self.assertEqual(w.digest(path,row),row['sha256'])
        self.assertRaises(ValueError,w.digest,path,dict(row,bytes=4))

    def test_input_authority_and_depth(self):
        z=np.array([[255,0]],np.uint8)
        imgs=dict(mask=np.ones_like(z),depth=z)
        meta=dict(sample='AF-H02',rights_ref='owner-20261226-one-instance-technical',
                  depth_map='inverse near-white, invalid black',near=10,far=20,depth_pins=[[0,0,255,10],[0,1,0,20]])
        run.authorize_input(meta,imgs)
        for change in [dict(rights_ref=None),dict(sample='house-demo-01-pad512'),dict(depth_pins=[]),dict(depth_pins=[[0,0,255,14],[0,1,0,20]])]:
            self.assertRaises(ValueError,run.authorize_input,dict(meta,**change),imgs)
        self.assertRaises(ValueError,run.authorize_input,meta,dict(imgs,depth=z[:,::-1]))

    def test_dispatch_order_and_deadline(self):
        from unittest.mock import patch
        args=Mock(stop_epoch=time.time()+3000)
        with patch.object(run.multiprocessing,'get_context') as ctx:
            process=ctx.return_value.Process
            process.return_value.is_alive.return_value=False
            process.return_value.exitcode=0
            run.dispatch(args,{})
            self.assertEqual([c.kwargs['args'][0] for c in process.call_args_list],list(run.CONTROL))
            process.return_value.join.assert_called_with(1200)

    def test_binding_mismatch(self):
        for public in (b'bad',b'ssh-ed25519 '+b'fixture'):
            self.assertRaises(ValueError,run.check_binding,'0'*64,public)

    def test_lock_and_cuda_variant(self):
        from urllib.parse import unquote
        rows=[]
        for item in (q.HERE/'linux.lock').read_text().splitlines():
            if ' @ ' in item:
                name=item.split()[0]
                version=unquote(item.rsplit('/',1)[1]).split('-')[1]
            else:
                name,version=item.split()[0].split('==')
            rows.append(dict(name=name,version=version))
        pe.check_lock(rows)
        self.assertRaises(ValueError,pe.check_lock,rows[:-1])
        next(r for r in rows if r['name']=='torch')['version']='2.6.0+cpu'
        self.assertRaises(ValueError,pe.check_lock,rows)

    def test_incomplete_tail_and_extra_exit(self):
        for row in synthetic():
            run.append(self.path,row)
        run.append(self.path,dict(arm='D',status='failed',failure='worker_exit'))
        count=q.counts(self.path)[1]
        self.assertEqual((count['not_started'],count['attempts']),(0,7))
        with (self.path/'attempts.jsonl').open('ab') as f:
            f.write(b'{"arm":')
        count=q.counts(self.path)[1]
        self.assertTrue(count['damaged_tail'])
        self.assertIsNone(count['not_started'])
        self.assertRaises(ValueError,q.export,self.path,{})

    def test_runtime_pairing(self):
        for key in ('attention','tf32','commit','lock','encoding','deterministic_algorithms'):
            rows=synthetic()
            rows[-1][key]='drift'
            self.assertRaises(ValueError,q.validate,rows)

    def test_preserve_corrupt_source_log_but_block_acceptance(self):
        from packages.A.GPU.restore_check import snapshot,restore
        src=self.path/'source'
        src.mkdir()
        (src/'attempts.jsonl').write_bytes(b'{}\n{"unfinished":')
        baseline=self.path/'original'
        record=self.path/'result'
        restored=self.path/'copy'
        digest=snapshot(src,baseline)
        with self.assertRaisesRegex(ValueError,'original logs damaged'):
            restore(src,restored,record,baseline,digest)
        evidence=json.loads(record.read_bytes())
        self.assertTrue(evidence['byte_verified'])
        self.assertEqual(evidence['invalid_log_lines'],[['attempts.jsonl',2]])
        self.assertEqual((restored/'attempts.jsonl').read_bytes(),(src/'attempts.jsonl').read_bytes())

    def test_first_worker_exit_is_real_parent_observation(self):
        args=Mock(stop_epoch=time.time()+3000,output=self.path)
        with patch.object(run.multiprocessing,'get_context') as context:
            worker=context.return_value.Process.return_value
            worker.is_alive.return_value=False
            worker.exitcode=9
            with self.assertRaises(RuntimeError):
                run.dispatch(args,{'environment':'fixture'})
        rows,info=q.counts(self.path)
        self.assertEqual((len(rows),info['not_started']),(1,5))
        row=rows[0]
        self.assertIs(row['synthetic'],False)
        self.assertEqual((row['run'],row['time_source'],row['failure']),
                         ('cold','parent_window','worker_exit'))
        self.assertLessEqual(row['start'],row['end'])

    def test_verified_transfer_only_separates_model_route(self):
        base={'mounted':True,'os':'Ubuntu 22.04','python':'3.11.18','gpu_pids':'','gpu':'profile',
              'listeners':'ok','processes':'ok','https':{'pypi.org':'200','github.com':'200',
              'download.pytorch.org/whl/cu124/torch':'200','huggingface.co':'000'}}
        self.assertRaises(ValueError,pe.validate,base)
        pe.validate(dict(base,model_transport='verified-transfer'))
        self.assertRaises(ValueError,pe.validate,dict(base,model_transport='other'))
        base['https']['pypi.org']='000'
        self.assertRaises(ValueError,pe.validate,dict(base,model_transport='verified-transfer'))

    def test_procfs_socket_inventory(self):
        for name in ('tcp','tcp6','udp','udp6'):
            (self.path/name).write_text('head\n1: A:B remote 0A\n2: D:E remote 07\n3: F:G remote 01\n')
        with patch.object(pe,'cmd',return_value=None):
            report=pe.listeners(self.path)
        self.assertEqual(len(report['bindings']),4)
        self.assertNotIn('remote',str(report))

    def test_staging_requires_two_matched_verified_transfer_receipts(self):
        from packages.A.GPU import staging
        paths=[self.path/'one',self.path/'two']
        b=dict(status='probe_ok',model_transport='verified-transfer',environment='test',
               cuda={'runtime':'12.4'},gpu_pids='',idle=[0]*5,time=time.time()-1)
        paths[0].write_text(json.dumps(dict(b,time=b['time']-130)))
        paths[1].write_text(json.dumps(b))
        staging.receipts(paths)
        for change in [dict(status='fail'),dict(environment='other'),dict(time=b['time']-20),
                       dict(idle=[99]*5),dict(model_transport='direct'),dict(gpu_pids='123')]:
            paths[1].write_text(json.dumps(dict(b,**change)))
            self.assertRaises(ValueError,staging.receipts,paths)

    def test_stage_rejects_wrong_ranges(self):
        import io
        from packages.A.GPU import staging
        row={'repo':'fixture','path':'test','revision':'fixed','bytes':8}
        part=self.path/'part'
        for status,header in ((200,'bytes 0-3/8'),(206,'bytes 4-7/8'),(206,'bytes 0-3/8')):
            response=io.BytesIO(b'1234')
            response.status=status
            response.headers={'Content-Range':header}
            with patch.object(staging.urllib.request,'build_opener') as build:
                build.return_value.open.return_value=response
                args=(row,part,0,3,time.time()+100)
                if status==206 and header=='bytes 0-3/8':
                    staging.pull(*args)
                    self.assertEqual(part.read_bytes(),b'1234')
                else:
                    self.assertRaises(ValueError,staging.pull,*args)
                    self.assertFalse(part.exists())

    def test_offline_lock_matches_exact_builds(self):
        from packages.A.GPU import wheel_cache
        (self.path/'locks').mkdir()
        path=self.path/'locks/linux.lock'
        path.write_bytes((q.HERE/'linux.lock').read_bytes().replace(b'\r\n',b'\n'))
        pins=wheel_cache.lock(self.path)
        self.assertEqual(len(pins),52)
        self.assertTrue(any(line.startswith('torch==2.6.0+cu124 ') for line in pins.values()))
        path.write_bytes(b'invalid')
        self.assertRaises(ValueError,wheel_cache.lock,self.path)

    def test_wheel_copy_interruption_never_publishes(self):
        from packages.A.GPU import wheel_cache as wc
        base=self.path/'cache'/'recovery'
        base.mkdir(parents=True)
        source=base/'fixture.whl'
        source.write_bytes(b'testPK\x05\x06')
        (self.path/'locks').mkdir()
        pins={wc.sha(source):'fixture==1'}
        with patch.object(wc,'lock',return_value=pins):
            with patch.object(wc.shutil,'copyfileobj',side_effect=OSError('interrupted')):
                self.assertRaises(OSError,wc.gather,self.path)
            published=base.parent/'verified'/source.name
            self.assertFalse(published.exists())
            self.assertTrue(wc.gather(self.path))
            self.assertEqual(wc.sha(published),wc.sha(source))

    def test_workspace_release_does_not_hide_other_live_allocations(self):
        for residual in (0,512):
            torch=Mock()
            torch.__version__='2.6.0+cu124'
            torch.version.cuda='12.4'
            cuda=torch.cuda
            cuda.device_count.return_value=1
            cuda.get_device_name.return_value='NVIDIA GeForce RTX 4090 D'
            cuda.get_device_properties.return_value.total_memory=24*2**30
            cuda.max_memory_allocated.return_value=13764096
            cuda.memory_allocated.side_effect=[0,8519680,residual]
            from unittest.mock import MagicMock
            tensor=MagicMock()
            tensor.__matmul__.return_value.__eq__.return_value.all.return_value=True
            torch.ones.return_value=tensor
            if residual:
                self.assertRaisesRegex(ValueError,'allocation',pe.cuda_probe,torch)
            else:
                data=pe.cuda_probe(torch)
                self.assertEqual((data['before'],data['after_tensors'],data['after']),(0,8519680,0))
                self.assertTrue(data['cleared_cublas_workspace'])
            torch._C._cuda_clearCublasWorkspaces.assert_called_once()

    def test_measurement_replay_rejects_timing_and_memory_drift(self):
        from packages.A.GPU.reconcile import perf
        sample=dict(epoch=101,device_used_mib=8,gpu_pct=4,cpu_pct=150,rss=2**22,host_available=2**29)
        row=dict(start=100,end=105,total_s=5,preprocess_s=.1,denoise_s=2,decode_s=.4,
                 save_s=.1,load_s=1,steps=2,step_s=[1,1],telemetry=[sample],
                 peak_allocated=2**20,peak_reserved=2**21)
        result=perf(row)
        self.assertEqual((result['allocated_mib'],result['reserved_mib'],result['device_peak_sample_mib']),(1,2,8))
        for delta in [dict(end=104),dict(step_s=[1,2]),dict(load_s=4),dict(peak_reserved=1),
                      dict(telemetry=[dict(sample,epoch=110)]),dict(telemetry=[dict(sample,gpu_pct=101)]),
                      dict(telemetry=[dict(sample,device_used_mib=True)]),dict(telemetry=[])]:
            self.assertRaises(ValueError,perf,dict(row,**delta))

    def test_cdn_transfer_validates_approved_object(self):
        from packages.A.GPU import cdn_transfer as transfer
        rows=w.files()
        item={'idx':7,'url':'https://us.aws.cdn.hf.co/public-object'}
        self.assertEqual(transfer.source(item,rows),rows[7])
        for bad in ({'idx':0},{'idx':True},{'idx':-1},{'idx':100},
                    {'url':'http://us.aws.cdn.hf.co/x'},{'url':'https://us.aws.cdn.hf.co.example.org/x'},
                    {'url':'https://example.org/x'}):
            self.assertRaises(ValueError,transfer.source,dict(item,**bad),rows)
        self.assertRaises(ValueError,transfer.Direct().redirect_request,None)

    def test_two_distinct_receipts_and_replayed_summaries(self):
        """Fabricated CPU fixtures in a temporary directory, never used as evidence."""
        from packages.A.GPU import reconcile as rec
        from packages.A.GPU.restore_check import manifest
        a=np.zeros((512,512),dtype=np.uint8)
        a[128:384,128:384]=255
        rgb=np.repeat(a[:,:,None],3,axis=2)
        images={'input':rgb,'canny':q.edges(rgb),'depth':a}
        receipts=[]
        for phase,start in [('smoke',1000),('paired',5000)]:
            folder=self.path/phase
            folder.mkdir()
            receipt=self.path/(phase+'.json')
            receipts.append(receipt)
            receipt.write_text(json.dumps(dict(time=start-30,status='probe_ok',cuda=dict(before=0,after=0),
                                               environment='fixture')))
            info=dict(commit='test-only',environment='fixture',phase=phase,inputs='fixture',script=run.fingerprint({}),
                      weights=run.fingerprint([]),preflight=q.sha(receipt.read_bytes()),lock='l',
                      fraction=.8,encoding='unit',deadline=start+100,config=q.CONFIG_SHA)
            for k,obj in [('input',{}),('scripts',{}),('models',[]),('run',info),('settings',q.config(q.HERE/'technical.json'))]:
                (folder/(k+'.json')).write_text(json.dumps(obj))
            for i,row in enumerate(synthetic()):
                dest=folder/(row['arm']+'-'+row['run']+'.png')
                Image.fromarray(np.roll(rgb,i,axis=1)).save(dest)
                row.update(info)
                row.update(start=start+i,end=start+i+1,load_s=.1,preprocess_s=.05,save_s=.05,decode_s=.05,
                           step_s=[.03]*12,output=q.sha(dest.read_bytes()),telemetry=[dict(epoch=start+i,
                           cpu_pct=4,gpu_pct=1,device_used_mib=12,host_available=1000,rss=100)])
                run.append(folder,row)
            q.export(folder,images)
        before=manifest(self.path)
        args=(self.path,self.path,'fixture',receipts[0],'test-only','smoke','paired')
        with patch.object(q,'inputs',return_value=({},images)):
            self.assertRaises(ValueError,rec.reconcile,*args)
            self.assertEqual(len(rec.reconcile(*args,receipts[1])['paired']),6)
            self.assertEqual(manifest(self.path),before)
            # Simulate a consistently rewritten local model manifest, without changing the receipt.
            original=rec.read
            def drift(path):
                data=original(path)
                if path==receipts[1]:
                    data.update(model_transport='offline-installed',local_assets={'sha256':'0'*64})
                return data
            with patch.object(rec,'read',side_effect=drift):
                self.assertRaisesRegex(ValueError,'probe asset drift',rec.reconcile,*args,receipts[1])
            path=self.path/'paired'/'metrics.json'
            data=json.loads(path.read_bytes())
            data['summary']['peak_allocated']=0
            path.write_text(json.dumps(data))
            self.assertRaisesRegex(ValueError,'summary drift',rec.reconcile,*args,receipts[1])

    def test_official_object_refuses_wrong_index(self):
        from packages.A.GPU import official_object
        for i in (-1,True,0,26):
            self.assertRaises(ValueError,official_object.get,i)

    def test_cdn_creates_parent_before_download_and_checks_assembled_bytes(self):
        from packages.A.GPU import cdn_transfer as transfer
        import hashlib
        raw=b'test'
        row=dict(repo='fixture/repository',path='inner/sample.safetensors',bytes=len(raw),
                 sha256=hashlib.sha256(raw).hexdigest())
        def write_bytes(url,start,end,total,tmp,stop):
            self.assertTrue((self.path/'models/repository/inner').is_dir())
            tmp.write_bytes(raw)
        with patch.object(w,'files',return_value=[row]),patch.object(transfer,'block',side_effect=write_bytes):
            transfer.ingest(dict(idx=0,url='https://us.aws.cdn.hf.co/test'),self.path,time.time()+100)
            self.assertEqual(w.target(self.path/'models',row).read_bytes(),raw)

    def test_offline_probe_requires_exact_assets_and_cannot_approve_downloads(self):
        models=self.path/'models'
        models.mkdir()
        (self.path/'code').mkdir()
        r={'model_transport':'offline-installed','mounted':True,'os':'Ubuntu 22.04',
           'python':'3.11.18','gpu_pids':'','gpu':'gpu','listeners':'ok','processes':'ok','https':{}}
        self.assertRaises(ValueError,pe.validate,r)
        with patch.object(pe,'__file__',str(self.path/'code/preflight.py')):
            self.assertRaisesRegex(ValueError,'model set',pe.verify_local_assets,r,models)
            with patch.object(w,'files',return_value=[]),patch.object(w,'verify',return_value=[{'bytes':3}]):
                pe.verify_local_assets(r,models)
                self.assertEqual(r['local_assets']['sha256'],run.fingerprint([{'bytes':3}]))
                (models/'extra').write_bytes(b'x')
                self.assertRaises(ValueError,pe.verify_local_assets,r,models)

    def test_scheduler_identity_sorts_only_default_field_names(self):
        cfg=dict(_use_default_values=['b','a'],a=0,b=1,trained_betas=[.01,.02])
        key=run.scheduler_identity(cfg)
        self.assertEqual(cfg['_use_default_values'],['b','a'])
        self.assertEqual(key,run.scheduler_identity(dict(cfg,_use_default_values=['a','b'])))
        for d in (dict(trained_betas=[.02,.01]),dict(a=1),dict(_use_default_values=['b'])):
            self.assertNotEqual(key,run.scheduler_identity(dict(cfg,**d)))
        self.assertRaises(ValueError,run.scheduler_identity,dict(cfg,_use_default_values=['a','a']))
