package control

import(
 "context"
 "errors"
 "log/slog"
 "time"

 "github.com/vanishs/boxweave/internal/install"
 "github.com/vanishs/boxweave/internal/state"
)

const automaticRecoveryInterval=time.Minute
const automaticRecoveryGrace=2*time.Minute

func(s *Service)automaticRecoveryLoop(ctx context.Context){
 ticker:=time.NewTicker(automaticRecoveryInterval);defer ticker.Stop()
 cursor:=""
 for{
  select{
  case <-ctx.Done():return
  case <-ticker.C:
   // Same maintenance admission gate as HTTP and retention. No
   // independent host scheduler, native dispatch, or recovery approval.
   func(){
    release,e:=install.AcquireForwardRequest();if e!=nil{return};defer release()
    if install.CheckOfflineRetirementFence()!=nil||install.CheckScopedRetirementFence()!=nil{return}
    work,cancel:=context.WithTimeout(ctx,20*time.Second);defer cancel()
    ids,e:=s.Store.AutomaticRecoveryCandidates(work,s.Native.Project,cursor,time.Now().Add(-automaticRecoveryGrace),8)
    if e!=nil{return}
    if len(ids)==0{cursor="";return}
    observer:=s.recoveryObserver(s.Native.Project)
    for _,id:=range ids{
     if work.Err()!=nil{return}
     attempt,stop:=context.WithTimeout(work,5*time.Second)
     settled,e:=observer.AutomaticReconcile(attempt,id);stop()
     cursor=id
     if e!=nil{
      if !errors.Is(e,state.ErrResourceLocked)&&!errors.Is(e,state.ErrConflict)&&!errors.Is(e,state.ErrNotFound)&&work.Err()==nil{
       slog.DebugContext(work,"automatic_recovery_deferred","operation_id",id)
      }
      continue
     }
     if settled{slog.InfoContext(work,"automatic_recovery_settled","operation_id",id)}
    }
    if len(ids)<8{cursor=""}
   }()
  }
 }
}
