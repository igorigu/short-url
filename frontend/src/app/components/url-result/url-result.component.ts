import { Component, Input, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { CopyBtnComponent } from "../copy-btn/copy-btn.component";
import { IconComponent } from '../icon/icon.component';
import { ShortenResponse, UrlService } from '../../services/url.service';
import { statsPageUrl } from '../../utils/stats-link';
import { formatApiDate, parseApiDate, relativeTime } from '../../utils/dates';
import { withoutProtocol } from '../../utils/urls';

@Component({
  selector: 'app-url-result',
  imports: [CopyBtnComponent, RouterLink, IconComponent],
  templateUrl: './url-result.component.html',
  styleUrl: './url-result.component.scss'
})
export class UrlResultComponent {
  @Input() result: ShortenResponse | null = null;

  private readonly urlService = inject(UrlService);
  showQr = false;

  qr(format: 'svg' | 'png', download = false): string {
    return this.result ? this.urlService.qrUrl(this.result.shortCode, format, download) : '';
  }

  readonly withoutProtocol = withoutProtocol;
  readonly formatApiDate = formatApiDate;

  get statsUrl(): string {
    return this.result ? statsPageUrl(this.result.shortCode, this.result.statsKey) : '';
  }

  get expiresIn(): string {
    return relativeTime(parseApiDate(this.result?.expiresAt));
  }
}
