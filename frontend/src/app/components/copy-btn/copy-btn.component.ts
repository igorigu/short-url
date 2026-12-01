import { Component, Input, OnDestroy } from '@angular/core';
import { IconComponent } from '../icon/icon.component';

@Component({
  selector: 'app-copy-btn',
  imports: [IconComponent],
  templateUrl: './copy-btn.component.html',
  styleUrl: './copy-btn.component.scss'
})
export class CopyBtnComponent implements OnDestroy {

  @Input() text = '';
  @Input() label = 'Copiar';
  @Input() variant: 'primary' | 'ghost' | 'icon' = 'primary';

  isCopied = false;
  private timer?: ReturnType<typeof setTimeout>;

  copyToClipboard() {
    navigator.clipboard.writeText(this.text).then(() => {
      this.isCopied = true;
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.isCopied = false, 2000);
    });
  }

  ngOnDestroy() {
    clearTimeout(this.timer);
  }
}
